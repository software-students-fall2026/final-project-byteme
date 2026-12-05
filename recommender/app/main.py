"""Recipe Recommender API."""

import os

from fastapi import FastAPI, HTTPException
from pymongo import MongoClient

from pydantic import BaseModel, Field

from app.normalize import normalize_list
from app.ranking import rank_recipes

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "recipes_app")

client = MongoClient(MONGO_URI)
recipes = client[MONGO_DB]["recipes"]

app = FastAPI(title="Recipe Recommender")


class RecommendRequest(BaseModel):
    """What the user sends to /recommendations."""

    ingredients: list[str]
    max_minutes: int | None = Field(None, gt=0)
    min_rating: float | None = Field(None, ge=0, le=5)
    limit: int = Field(10, ge=1, le=50)


@app.get("/health")
def health_check():
    """Check that the API service is running."""
    return {"status": "ok"}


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
    if not user_ingredients:
        raise HTTPException(status_code=422, detail="Provide at least 1 ingredient")

    query = {"ingredients_normalized": {"$in": user_ingredients}}
    if request.max_minutes is not None:
        query["minutes"] = {"$lte": request.max_minutes}
    if request.min_rating is not None:
        query["avg_rating"] = {"$gte": request.min_rating}

    fields = {
        "_id": 0,
        "recipe_id": 1,
        "name": 1,
        "minutes": 1,
        "avg_rating": 1,
        "ingredients_normalized": 1,
    }
    options = list(recipes.find(query, fields))
    results = rank_recipes(options, user_ingredients, request.limit)
    return {"ingredients": user_ingredients, "count": len(results), "results": results}
