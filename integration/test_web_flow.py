"""Exercise the running web app, real API and bundled sample database over HTTP."""

from collections import defaultdict
from html.parser import HTMLParser
import os
import re
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener
import uuid

BASE_URL = os.getenv("WEB_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
PASSWORD = "integration-pass-123"


class Page(HTMLParser):
    """Read form controls and visible content without depending on HTML whitespace."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.forms = []
        self.links = []
        self.elements = defaultdict(list)
        self.text_parts = []
        self.current_form = None
        self.captures = []
        self.ignored = 0
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"style", "script"}:
            self.ignored += 1
        if tag == "form":
            self.current_form = {**attrs, "controls": []}
            self.forms.append(self.current_form)
        if tag in {"input", "textarea"} and self.current_form is not None:
            self.current_form["controls"].append(attrs)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        if tag in {"h2", "strong", "li", "td"}:
            self.captures.append((tag, []))

    def handle_endtag(self, tag):
        if tag in {"style", "script"}:
            self.ignored -= 1
        if tag == "form":
            self.current_form = None
        for index in range(len(self.captures) - 1, -1, -1):
            name, parts = self.captures[index]
            if name == tag:
                self.elements[tag].append(" ".join(" ".join(parts).split()))
                del self.captures[index]
                break

    def handle_data(self, data):
        if not self.ignored:
            self.text_parts.append(data)
            for _tag, parts in self.captures:
                parts.append(data)

    @property
    def text(self):
        """Visible page text, normalized for assertions."""
        return " ".join(" ".join(self.text_parts).split())


class WebTestCase(unittest.TestCase):
    """Helpers make real requests; no Flask test client or mocked API is used."""

    sign_up = True

    @classmethod
    def setUpClass(cls):
        """Keep cookies per test class, and by default, sign up a fresh user."""
        super().setUpClass()
        cls.opener = build_opener(HTTPCookieProcessor())
        if cls.sign_up:
            cls.register_user()

    @classmethod
    def register_user(cls):
        """Register a new user for testing purposes."""
        username = "testuser_" + uuid.uuid4().hex[:12]
        payload = urlencode(
            {"username": username, "password": PASSWORD, "confirm_password": PASSWORD}
        ).encode()
        request = Request(
            BASE_URL + "/register",
            data=payload,
        )
        response = cls.opener.open(request, timeout=30)
        with response:
            html = response.read().decode("utf-8")
        if f"Hi, {username}" not in Page(html).text:
            raise AssertionError(f"Sign up did not log in {username}")

    def request_page(self, path, data=None, expected=200):
        self.assertTrue(path.startswith("/") and not path.startswith("//"))
        payload = None if data is None else urlencode(data, doseq=True).encode()
        request = Request(BASE_URL + path, data=payload)
        try:
            response = self.opener.open(request, timeout=30)
        except HTTPError as error:
            response = error
        with response:
            html = response.read().decode("utf-8")
            self.assertEqual(
                response.status, expected, f"{path}: unexpected HTTP status"
            )
            self.assertIn("text/html", response.headers.get("Content-Type", ""))
        self.assertNotIn("Traceback (most recent call last)", html)
        return Page(html)

    def form(self, page, action, method="post"):
        forms = [form for form in page.forms if form.get("action") == action]
        self.assertEqual(len(forms), 1, f"Expected one {action} form")
        self.assertEqual(forms[0].get("method", "get").lower(), method)
        return forms[0]

    def choices(self, page):
        """Read recipe IDs from actual selection controls, not hardcoded URLs alone."""
        return {
            control["value"]
            for form in page.forms
            for control in form["controls"]
            if control.get("name") == "recipe_ids" and control.get("type") == "checkbox"
        }

    def shopping_payload(self, page, recipe_ids):
        form = self.form(page, "/shopping-list")
        self.assertTrue(set(recipe_ids).issubset(self.choices(page)))
        fields = [
            (control["name"], control.get("value", ""))
            for control in form["controls"]
            if control.get("type") == "hidden" and "name" in control
        ]
        return fields + [("recipe_ids", recipe_id) for recipe_id in recipe_ids]


class WebFlowTests(WebTestCase):
    """Validate server-rendered user flows with the real bundled sample recipes."""

    def test_input_results_detail_and_combined_shopping_list(self):
        """Follow real form actions and recipe links; preserve hidden user state."""
        home = self.request_page("/")
        form = self.form(home, "/recommend")
        self.assertTrue(
            {
                "ingredients",
                "max_minutes",
                "min_rating",
                "max_calories",
                "tags",
                "exclude",
                "assume_pantry",
            }.issubset({control.get("name") for control in form["controls"]})
        )
        self.assertIn("Popular tags:", home.text)
        results = self.request_page(
            form["action"],
            {
                "ingredients": "eggs, bread, butter",
                "max_minutes": "20",
                "min_rating": "5",
                "assume_pantry": "on",
            },
        )
        self.assertTrue({"1", "7"}.issubset(self.choices(results)))
        link = next(
            (url for url in results.links if re.fullmatch(r"/recipe/1", url)), None
        )
        self.assertIsNotNone(link, "Pancake result must link to its details")
        detail = self.request_page(link)
        self.assertIn("Simple Pancakes", detail.elements["h2"])
        self.assertIn("mix everything", detail.elements["li"])
        self.assertIn("350.0 kcal", detail.elements["td"])

        payload = self.shopping_payload(results, ["1", "7"])
        self.assertEqual(
            {value for name, value in payload if name == "have"},
            {"egg", "bread", "butter"},
        )
        self.assertIn(("assume_pantry", "true"), payload)
        shopping = self.request_page("/shopping-list", payload)
        self.assertIn("Generated for 2 selected recipe(s).", shopping.text)
        # Milk is needed by both recipes but should appear only once.
        self.assertCountEqual(
            [name.lower() for name in shopping.elements["strong"]],
            ["cinnamon", "flour", "milk"],
        )
        self.assertIn("simple pancakes", shopping.text)
        self.assertIn("french toast", shopping.text)

    def test_filters_reach_the_real_api(self):
        """Time, rating, calorie, exclusion and tag filters change the recipe choices."""
        cases = [
            ({"max_minutes": "9"}, {"6"}),
            ({"min_rating": "5"}, {"1", "7"}),
            ({"max_calories": "225"}, {"2", "6"}),
            ({"exclude": "milk"}, {"2", "6", "13"}),
            ({"tags": "vegetarian, quick"}, {"6", "7", "13"}),
        ]
        for filters, expected in cases:
            with self.subTest(filters=filters):
                results = self.request_page(
                    "/recommend", {"ingredients": "eggs", **filters}
                )
                self.assertEqual(self.choices(results), expected)

    def test_pantry_choice_survives_results_to_shopping_list(self):
        """Check the hidden pantry field and actual salt omission/inclusion."""
        for assume_pantry in (False, True):
            with self.subTest(assume_pantry=assume_pantry):
                fields = {"ingredients": "eggs, tomatoes, olive oil"}
                if assume_pantry:
                    fields["assume_pantry"] = "on"
                results = self.request_page("/recommend", fields)
                payload = self.shopping_payload(results, ["2"])
                self.assertIn(("assume_pantry", str(assume_pantry).lower()), payload)
                shopping = self.request_page("/shopping-list", payload)
                self.assertEqual(
                    [name.lower() for name in shopping.elements["strong"]],
                    [] if assume_pantry else ["salt"],
                )
                if assume_pantry:
                    self.assertIn(
                        "You already have all the required ingredients!", shopping.text
                    )

    def test_empty_and_invalid_recommendation_inputs(self):
        """Empty results are friendly; invalid forms return actionable errors."""
        empty = self.request_page(
            "/recommend", {"ingredients": "ingredient-not-in-sample"}
        )
        self.assertIn("No matching recipes found.", empty.text)
        self.assertFalse(self.choices(empty))
        for fields, message in [
            ({"ingredients": " "}, "Please enter at least one ingredient."),
            (
                {"ingredients": "eggs", "max_minutes": "bad"},
                "Please enter valid filter values.",
            ),
            (
                {"ingredients": "eggs", "max_calories": "-1"},
                "Please enter valid filter values.",
            ),
        ]:
            with self.subTest(fields=fields):
                page = self.request_page("/recommend", fields, expected=400)
                self.assertIn(message, page.text)
                self.form(page, "/recommend")

    def test_search_links_and_empty_results(self):
        """Name search renders usable detail links and handles missing matches."""
        home = self.request_page("/")
        form = self.form(home, "/search", method="get")
        found = self.request_page(form["action"] + "?" + urlencode({"q": "OMELETTE"}))
        self.assertIn("/recipe/2", found.links)
        self.assertIn("Tomato Omelette", found.text)
        detail = self.request_page("/recipe/2")
        self.assertIn("beat the eggs", detail.elements["li"])
        empty = self.request_page("/search?" + urlencode({"q": "no-such-recipe"}))
        self.assertIn("No recipes found for this search.", empty.text)

    def test_invalid_search_selection_and_missing_recipe(self):
        """Error pages preserve expected HTTP statuses instead of failing with 500."""
        cases = [
            ("/search?q=", None, 400, "Please enter a search term"),
            ("/recipe/999999", None, 404, "The requested recipe could not be found."),
            ("/shopping-list", {}, 400, "Please select at least one recipe."),
            ("/shopping-list", {"recipe_ids": "bad"}, 400, "Invalid recipe selection."),
            (
                "/shopping-list",
                {"recipe_ids": "999999"},
                404,
                "The requested recipe could not be found.",
            ),
        ]
        for path, fields, status, message in cases:
            with self.subTest(path=path, fields=fields):
                page = self.request_page(path, fields, expected=status)
                self.assertIn(message, page.text)


class LoginRequiredTests(WebTestCase):
    """Tests for pages that require login."""

    sign_up = False

    def test_shopping_list_requires_login(self):
        """Accessing the shopping list without being logged in redirects to login."""
        page = self.request_page("/shopping-list", {"recipe_ids": "2"})
        self.form(page, "/login")
        self.assertNotIn("Generated for", page.text)


@unittest.skipUnless(
    os.getenv("EXPECT_API_UNAVAILABLE") == "1",
    "Run only after stopping the isolated API",
)
class ApiUnavailableTests(WebTestCase):
    """Run explicitly while the test API is stopped; the web process stays running."""

    def test_input_page_remains_available(self):
        """Optional tag loading must not take down the ingredient form."""
        self.form(self.request_page("/"), "/recommend")

    def test_api_dependent_pages_report_friendly_errors(self):
        """All web-to-API request types fail gracefully during a real outage."""
        cases = [
            ("/recommend", {"ingredients": "eggs"}),
            ("/recipe/2", None),
            ("/shopping-list", {"recipe_ids": "2"}),
            ("/search?q=omelette", None),
        ]
        for path, fields in cases:
            with self.subTest(path=path):
                page = self.request_page(path, fields, expected=502)
                self.assertIn("temporarily unavailable", page.text)


if __name__ == "__main__":
    unittest.main()
