"""Import well-rated recipes from CSV files into MongoDB."""

import csv
import os
from pathlib import Path

from pymongo import MongoClient, ReplaceOne

from clean import clean_recipe
from validate import check_data_dir


def read_rows(path):
    """Yield the rows of a CSV file as dictionaries."""
    with open(path, newline="", encoding="utf-8") as file:
        yield from csv.DictReader(file)


def load_ratings(rows):
    """Return {recipe_id: (average, count)}, skipping bad rows and 0 ratings."""
    totals = {}
    for row in rows:
        try:
            rating = int(row["rating"])
            recipe_id = int(row["recipe_id"])
        except (KeyError, TypeError, ValueError):
            continue
        if rating == 0:
            continue
        total, count = totals.get(recipe_id, (0, 0))
        totals[recipe_id] = (total + rating, count + 1)
    return {key: (total / count, count) for key, (total, count) in totals.items()}


def select_recipes(rows, ratings, limit, min_ratings):
    """Clean the rows and keep the best rated recipes."""
    selected = []
    for row in rows:
        recipe = clean_recipe(row)
        if recipe is None:
            continue
        average, count = ratings.get(recipe["recipe_id"], (0, 0))
        if count < min_ratings:
            continue
        recipe["avg_rating"] = round(average, 2)
        recipe["rating_count"] = count
        selected.append(recipe)
    selected.sort(key=lambda r: (-r["avg_rating"], -r["rating_count"], r["recipe_id"]))
    return selected[:limit]


def save_recipes(collection, recipes):
    """Insert or replace recipes so repeated runs create no duplicates."""
    collection.create_index("recipe_id", unique=True)
    collection.create_index("ingredients_normalized")
    operations = [
        ReplaceOne({"recipe_id": r["recipe_id"]}, r, upsert=True) for r in recipes
    ]
    if operations:
        collection.bulk_write(operations)
    return len(operations)


def run():
    """Run the import using settings from environment variables."""
    data_dir = Path(os.getenv("DATA_DIR", "sample_data"))
    check_data_dir(data_dir)
    ratings = load_ratings(read_rows(data_dir / "RAW_interactions.csv"))
    recipes = select_recipes(
        read_rows(data_dir / "RAW_recipes.csv"),
        ratings,
        limit=int(os.getenv("RECIPE_LIMIT", "5000")),
        min_ratings=int(os.getenv("MIN_RATINGS", "5")),
    )
    client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
    collection = client[os.getenv("MONGO_DB", "recipes_app")]["recipes"]
    saved = save_recipes(collection, recipes)
    client.close()
    print(f"Imported {saved} recipes")
    return saved


if __name__ == "__main__":
    run()
