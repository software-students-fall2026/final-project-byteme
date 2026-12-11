"""Flask web application for ByteMe Recipe Finder."""

import re

from flask import Flask, jsonify, render_template, request
from api_client import RecommenderError, get_recommendations

app = Flask(__name__)


def parse_ingredients(raw):
    """Convert comma-separated or newline-separated input into a list."""
    return [item.strip() for item in re.split(r"[,\n]+", raw) if item.strip()]


@app.get("/")
def index():
    """Render the ingredient input page."""
    return render_template("index.html")


@app.get("/health")
def health():
    """Report whether the web application is running."""
    return jsonify({"status": "ok"})


@app.post("/recommend")
def recommend():
    """Validate input and display recipe recommendations."""
    raw = request.form.get("ingredients", "")
    ingredients = parse_ingredients(raw)

    if not ingredients:
        return (
            render_template(
                "index.html",
                error="Please enter at least one ingredient.",
                ingredients=raw,
            ),
            400,
        )

    payload = {
        "ingredients": ingredients,
        "assume_pantry": "assume_pantry" in request.form,
        "limit": 10,
    }

    try:
        for field, converter in (
            ("max_minutes", int),
            ("min_rating", float),
            ("max_calories", float),
        ):
            value = request.form.get(field, "").strip()
            if value:
                payload[field] = converter(value)

        if (
            payload.get("max_minutes", 1) <= 0
            or not 0 <= payload.get("min_rating", 0) <= 5
            or not 0 < payload.get("max_calories", 1) < float("inf")
        ):
            raise ValueError("Invalid filter")

    except ValueError:
        return (
            render_template(
                "index.html",
                error="Please enter valid filter values.",
                ingredients=raw,
            ),
            400,
        )

    try:
        data = get_recommendations(payload)

    except RecommenderError as error:
        return (
            render_template(
                "index.html",
                error=str(error),
                ingredients=raw,
            ),
            502,
        )

    return render_template(
        "results.html",
        recipes=data["results"],
        ingredients=data["ingredients"],
        count=data["count"],
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
