"""Flask web application for ByteMe Recipe Finder."""

import os
import re
import secrets

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from api_client import (
    RecommenderError,
    get_recommendations,
    get_recipe,
    get_shopping_list,
    search_recipes,
    get_tags,
)
from auth import auth
from my_list import my_list

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.register_blueprint(auth)
app.register_blueprint(my_list)


def parse_ingredients(raw):
    """Convert comma-separated or newline-separated input into a list."""
    return [item.strip() for item in re.split(r"[,\n]+", raw) if item.strip()]


def render_index(form=None, error=None, status=200):
    """Render the input page with optional popular tags."""
    try:
        tags = get_tags().get("tags", [])
    except RecommenderError:
        tags = []

    return (
        render_template(
            "index.html",
            tags=tags,
            form=form or {},
            error=error,
        ),
        status,
    )


def build_recommendation_payload(form):
    """Validate recommendation inputs and build the API payload."""
    ingredients = parse_ingredients(form.get("ingredients", ""))

    if not ingredients:
        raise ValueError("Please enter at least one ingredient.")

    payload = {
        "ingredients": ingredients,
        "assume_pantry": "assume_pantry" in form,
        "limit": 10,
    }

    for field, converter in (
        ("max_minutes", int),
        ("min_rating", float),
        ("max_calories", float),
    ):
        value = form.get(field, "").strip()

        if value:
            try:
                payload[field] = converter(value)
            except ValueError as error:
                raise ValueError("Please enter valid filter values.") from error

    if (
        payload.get("max_minutes", 1) <= 0
        or not 0 <= payload.get("min_rating", 0) <= 5
        or not 0 < payload.get("max_calories", 1) < float("inf")
    ):
        raise ValueError("Please enter valid filter values.")

    excluded = parse_ingredients(form.get("exclude", ""))

    tags = parse_ingredients(form.get("tags", ""))

    if len(excluded) > 20 or len(tags) > 20:
        raise ValueError("Please enter no more than 20 exclusions or tags.")

    if excluded:
        payload["exclude"] = excluded

    if tags:
        payload["tags"] = tags

    return payload


@app.get("/")
def index():
    """Render the ingredient input page."""
    return render_index()


@app.get("/health")
def health():
    """Report whether the web application is running."""
    return jsonify({"status": "ok"})


@app.post("/recommend")
def recommend():
    """Validate input and display recipe recommendations."""
    try:
        payload = build_recommendation_payload(request.form)

    except ValueError as error:
        return render_index(
            form=request.form,
            error=str(error),
            status=400,
        )

    try:
        data = get_recommendations(payload)

    except RecommenderError as error:
        return render_index(
            form=request.form,
            error=str(error),
            status=error.status_code,
        )

    return render_template(
        "results.html",
        recipes=data["results"],
        ingredients=data["ingredients"],
        count=data["count"],
        assume_pantry=payload["assume_pantry"],
    )


@app.get("/recipe/<int:recipe_id>")
def recipe_detail(recipe_id):
    """Display the full details of a selected recipe."""
    try:
        recipe = get_recipe(recipe_id)

    except RecommenderError as error:
        return (
            render_template(
                "error.html",
                error=str(error),
            ),
            error.status_code,
        )

    return render_template(
        "recipe.html",
        recipe=recipe,
    )


def build_shopping_payload(form):
    """Validate selected recipes and build a shopping list request."""
    raw_ids = form.getlist("recipe_ids")

    if not raw_ids:
        raise ValueError("Please select at least one recipe.")

    try:
        recipe_ids = list(dict.fromkeys(int(item) for item in raw_ids))
    except ValueError as error:
        raise ValueError("Invalid recipe selection.") from error

    if len(recipe_ids) > 20:
        raise ValueError("Please select no more than 20 recipes.")

    ingredients = [
        item for raw in form.getlist("have") for item in parse_ingredients(raw)
    ]

    return {
        "recipe_ids": recipe_ids,
        "have": ingredients,
        "assume_pantry": (form.get("assume_pantry") == "true"),
    }


@app.post("/shopping-list")
def shopping_list():
    """Generate a shopping list for selected recipes."""
    if "username" not in session:
        return redirect(url_for("auth.login"))
    try:
        payload = build_shopping_payload(request.form)

    except ValueError as error:
        return (
            render_template(
                "error.html",
                error=str(error),
            ),
            400,
        )

    try:
        data = get_shopping_list(payload)

    except RecommenderError as error:
        return (
            render_template(
                "error.html",
                error=str(error),
            ),
            error.status_code,
        )

    recipes = data.get("recipes", [])

    return render_template(
        "shopping_list.html",
        items=data["items"],
        recipe_count=data["recipe_count"],
        recipes=recipes,
        recipe_links={recipe["name"]: recipe["recipe_id"] for recipe in recipes},
    )


@app.get("/search")
def search():
    """Search recipes by name."""
    query = request.args.get("q", "").strip()

    if not query or len(query) > 100:
        return (
            render_template(
                "error.html",
                error="Please enter a search term of 1 to 100 characters.",
            ),
            400,
        )

    try:
        data = search_recipes(query)

    except RecommenderError as error:
        return (
            render_template(
                "error.html",
                error=str(error),
            ),
            error.status_code,
        )

    return render_template(
        "search_results.html",
        recipes=data["results"],
        count=data["count"],
        query=query,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
