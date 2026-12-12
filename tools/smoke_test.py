"""Check the running recipe API without changing its data."""

import argparse
import json
import math
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class SmokeFailure(Exception):
    """An API request failed or returned an unusable response."""


def base_url(value):
    """Accept an HTTP(S) base URL, including an optional route prefix."""
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise argparse.ArgumentTypeError("Invalid API URL") from error
    valid_host = parsed.scheme in {"http", "https"} and parsed.hostname and port != 0
    has_credentials = parsed.username is not None or parsed.password is not None
    if (
        not valid_host
        or has_credentials
        or parsed.query
        or parsed.fragment
        or any(character.isspace() for character in value)
    ):
        raise argparse.ArgumentTypeError(
            "Use an http:// or https:// URL without credentials, query or fragment"
        )
    return value.rstrip("/")


def positive_timeout(value):
    """Require a finite positive request timeout."""
    try:
        number = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Timeout must be a positive number") from error
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("Timeout must be a finite positive number")
    return number


def request_json(url, path, timeout, payload=None):
    """Send a JSON request and keep response bodies out of failure messages."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url + path,
        data=data,
        headers={"Accept": "application/json", "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            body = json.load(response)
    except HTTPError as error:
        raise SmokeFailure(f"{path}: HTTP {error.code}") from error
    except (URLError, OSError) as error:
        raise SmokeFailure(f"{path}: connection failed or request timed out") from error
    except (ValueError, UnicodeError) as error:
        raise SmokeFailure(f"{path}: response is not valid JSON") from error
    if not isinstance(body, dict):
        raise SmokeFailure(f"{path}: expected a JSON object")
    return body


def string_list(value):
    """Check a list of nonempty strings, allowing an empty list."""
    return isinstance(value, list) and all(
        isinstance(item, str) and item.strip() for item in value
    )


def check_shopping_list(shopping, selected):
    """Check missing ingredients and recipe references across endpoint responses."""
    items = shopping.get("items")
    if shopping.get("recipe_count") != 1 or not isinstance(items, list):
        raise SmokeFailure("/shopping-list: invalid recipe count or items")
    names = []
    for item in items:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("ingredient"), str)
            or not item["ingredient"].strip()
            or item.get("used_in") != [selected["name"]]
        ):
            raise SmokeFailure("/shopping-list: invalid ingredient or recipe reference")
        names.append(item["ingredient"])
    if len(names) != len(set(names)) or set(names) != set(
        selected["missing_ingredients"]
    ):
        raise SmokeFailure(
            "/shopping-list: items do not match the recipe's missing ingredients"
        )


def run_checks(url, ingredients, timeout):
    """Verify health, recommendations, recipe details and shopping-list consistency."""
    for path, status in (("/health", "ok"), ("/ready", "ready")):
        if request_json(url, path, timeout).get("status") != status:
            raise SmokeFailure(f"{path}: unexpected service status")
        print(f"PASS {path}")

    recommendations = request_json(
        url,
        "/recommendations",
        timeout,
        {"ingredients": ingredients, "limit": 1, "assume_pantry": False},
    )
    results = recommendations.get("results")
    if not isinstance(results, list):
        raise SmokeFailure("/recommendations: expected a results list")
    if not results:
        raise SmokeFailure(
            "/recommendations: no matching recipes; import data or choose other ingredients"
        )
    if recommendations.get("count") != len(results) or len(results) != 1:
        raise SmokeFailure("/recommendations: unexpected result count")
    selected = results[0]
    if not isinstance(selected, dict):
        raise SmokeFailure("/recommendations: incomplete recipe result")
    recipe_id = selected.get("recipe_id")
    if not isinstance(recipe_id, int) or isinstance(recipe_id, bool):
        raise SmokeFailure("/recommendations: invalid recipe ID")
    if (
        not isinstance(selected.get("name"), str)
        or not selected["name"].strip()
        or not string_list(selected.get("missing_ingredients"))
    ):
        raise SmokeFailure("/recommendations: incomplete recipe result")
    print("PASS /recommendations")

    detail = request_json(url, f"/recipes/{recipe_id}", timeout)
    if detail.get("recipe_id") != recipe_id or detail.get("name") != selected["name"]:
        raise SmokeFailure("/recipes: recipe does not match recommendation")
    if (
        not string_list(detail.get("steps"))
        or not detail["steps"]
        or not string_list(detail.get("ingredients_normalized"))
        or not detail["ingredients_normalized"]
    ):
        raise SmokeFailure(
            "/recipes: missing details or recipe does not match recommendation"
        )
    print("PASS /recipes/{recipe_id}")

    shopping = request_json(
        url,
        "/shopping-list",
        timeout,
        {"recipe_ids": [recipe_id], "have": ingredients, "assume_pantry": False},
    )
    check_shopping_list(shopping, selected)
    print("PASS /shopping-list")


def main(argv=None):
    """Return 0 for success, 1 for API failures; argparse uses 2 for invalid arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", type=base_url, default="http://localhost:8000")
    parser.add_argument("--timeout", type=positive_timeout, default=10.0)
    parser.add_argument(
        "--ingredients", nargs="+", default=["eggs", "tomatoes", "olive oil"]
    )
    args = parser.parse_args(argv)
    ingredients = [value.strip() for value in args.ingredients]
    if any(not value for value in ingredients):
        parser.error("Ingredients must not be blank")
    try:
        run_checks(args.base_url, ingredients, args.timeout)
    except SmokeFailure as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    print("API smoke test passed (5 checks).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
