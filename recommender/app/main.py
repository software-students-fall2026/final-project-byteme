"""Recipe Recommender API."""

import os
import re

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from pymongo import MongoClient, timeout
from pymongo.errors import PyMongoError

from pydantic import BaseModel, Field

from app.normalize import normalize_list
from app.pantry import PANTRY_STAPLES
from app.ranking import contains_any, rank_recipes
from app.shopping import create_shopping_list

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "recipes_app")

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
recipes = client[MONGO_DB]["recipes"]

SUMMARY_FIELDS = {
    "_id": 0,
    "recipe_id": 1,
    "name": 1,
    "minutes": 1,
    "avg_rating": 1,
    "ingredients_normalized": 1,
    "nutrition": 1,
}


def create_indexes(collection):
    """Create indexes used by the recommendation filters."""
    collection.create_index("minutes")
    collection.create_index("avg_rating")
    collection.create_index("nutrition.calories")
    collection.create_index("tags")


def owned_staples(assume_pantry):
    """Return the pantry staples to treat as owned, or none."""
    return PANTRY_STAPLES if assume_pantry else frozenset()


@asynccontextmanager
async def lifespan(_app):
    """Run setup when the API starts."""
    create_indexes(collection=recipes)
    yield


def clean_tags(tags):
    """Make tags lowercase, strip whitespace, and remove duplicates."""
    result = []
    for tag in tags:
        tag = tag.strip().lower()
        if tag and tag not in result:
            result.append(tag)
    return result


app = FastAPI(title="Recipe Recommender", lifespan=lifespan)


class RecommendRequest(BaseModel):
    """What the user sends to /recommendations."""

    ingredients: list[str]
    max_minutes: int | None = Field(None, gt=0)
    min_rating: float | None = Field(None, ge=0, le=5)
    max_calories: float | None = Field(None, gt=0)
    limit: int = Field(10, ge=1, le=50)
    assume_pantry: bool = True
    exclude: list[str] = Field(default=[], max_length=20)
    tags: list[str] = Field(default=[], max_length=20)


class ShoppingListRequest(BaseModel):
    """What the user sends to /shopping-list."""

    recipe_ids: list[int] = Field(min_length=1, max_length=20)
    have: list[str] = []
    assume_pantry: bool = True


@app.get("/health")
def health_check():
    """Check that the API service is running."""
    return {"status": "ok"}


@app.get("/ready")
def readiness_check():
    """Check database connectivity without exposing connection details."""
    try:
        with timeout(5):
            recipes.database.command("ping")
    except PyMongoError as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error
    return {"status": "ready"}


@app.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int):
    """Get a recipe by its ID."""
    recipe = recipes.find_one({"recipe_id": recipe_id}, {"_id": 0})
    if not recipe:
        raise HTTPException(status_code=404, detail=f"Recipe {recipe_id} not found")
    return recipe


@app.post("/recommendations")
def recommend(request: RecommendRequest):
    """Get recipe recommendations based on user ingredients and filters."""
    user_ingredients = normalize_list(request.ingredients)
    excluded = normalize_list(request.exclude)
    tags = clean_tags(request.tags)
    if not user_ingredients:
        raise HTTPException(status_code=422, detail="Provide at least 1 ingredient")

    query = {"ingredients_normalized": {"$in": user_ingredients}}
    if request.max_minutes is not None:
        query["minutes"] = {"$lte": request.max_minutes}
    if request.min_rating is not None:
        query["avg_rating"] = {"$gte": request.min_rating}
    if request.max_calories is not None:
        query["nutrition.calories"] = {"$lte": request.max_calories}
    if tags:
        query["tags"] = {"$all": tags}

    options = list(recipes.find(query, SUMMARY_FIELDS))
    options = [
        recipe
        for recipe in options
        if not contains_any(recipe["ingredients_normalized"], excluded)
    ]
    ignore = owned_staples(request.assume_pantry)
    results = rank_recipes(options, user_ingredients, request.limit, ignore)
    return {"ingredients": user_ingredients, "count": len(results), "results": results}


@app.post("/shopping-list")
def shopping_list(request: ShoppingListRequest):
    """Get a shopping list of missing ingredients for the recommended recipes."""
    recipe_ids = set(request.recipe_ids)
    found = list(recipes.find({"recipe_id": {"$in": list(recipe_ids)}}, SUMMARY_FIELDS))
    found_ids = {r["recipe_id"] for r in found}
    missing_ids = sorted(recipe_ids - found_ids)
    if missing_ids:
        raise HTTPException(
            status_code=404, detail=f"Recipes with IDs {missing_ids} not found"
        )

    have = normalize_list(request.have)
    items = create_shopping_list(found, have, owned_staples(request.assume_pantry))
    recipe_links = sorted(
        ({"recipe_id": r["recipe_id"], "name": r["name"]} for r in found),
        key=lambda x: x["name"],
    )
    return {"recipe_count": len(found), "items": items, "recipes": recipe_links}


@app.get("/tags")
def common_tags(limit: int = Query(20, ge=1, le=100)):
    """Get the most common recipe tags, most used first."""
    pipeline = [
        {"$unwind": "$tags"},
        {"$group": {"_id": "$tags", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": limit},
    ]
    rows = recipes.aggregate(pipeline)
    return {"tags": [{"tag": row["_id"], "count": row["count"]} for row in rows]}


@app.get("/recipes")
def search_recipes(
    search: str = Query(min_length=1, max_length=100),
    limit: int = Query(20, ge=1, le=50),
):
    """Search recipes by name."""
    term = search.strip()
    if not term:
        raise HTTPException(status_code=422, detail="Provide a recipe name")
    query = {"name": {"$regex": re.escape(term), "$options": "i"}}
    fields = {"_id": 0, "recipe_id": 1, "name": 1, "minutes": 1, "avg_rating": 1}
    found = list(
        recipes.find(query, fields).sort([("avg_rating", -1), ("name", 1)]).limit(limit)
    )
    return {"search": term, "count": len(found), "results": found}
