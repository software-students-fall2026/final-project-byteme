"""Shared test setup: a fake database filled with a few recipes."""

import mongomock
import pytest
from fastapi.testclient import TestClient

from app import main

SAMPLE_RECIPES = [
    {
        "recipe_id": 1,
        "name": "simple pancakes",
        "minutes": 20,
        "avg_rating": 5.0,
        "ingredients_normalized": ["butter", "egg", "flour", "milk"],
        "steps": ["mix everything", "cook in a pan"],
        "nutrition": {"calories": 350.0},
        "tags": ["breakfast", "sweet"],
    },
    {
        "recipe_id": 2,
        "name": "tomato omelette",
        "minutes": 10,
        "avg_rating": 4.0,
        "ingredients_normalized": ["egg", "olive oil", "salt", "tomato"],
        "steps": ["beat the eggs", "fry with tomatoes"],
        "nutrition": {"calories": 220.0},
        "tags": ["breakfast", "quick", "vegetarian"],
    },
    {
        "recipe_id": 3,
        "name": "garlic pasta",
        "minutes": 25,
        "avg_rating": 5.0,
        "ingredients_normalized": ["garlic", "olive oil", "pasta", "salt"],
        "steps": ["boil pasta", "toss with garlic and olive oil"],
        "nutrition": {"calories": 480.0},
        "tags": ["dinner", "vegetarian"],
    },
    {
        "recipe_id": 4,
        "name": "fruit salad",
        "minutes": 15,
        "avg_rating": 4.0,
        "ingredients_normalized": ["apple", "banana", "honey"],
        "steps": ["chop the fruit", "mix with honey"],
        "nutrition": {"calories": 150.0},
        "tags": ["snack", "healthy", "vegan", "vegetarian"],
    },
    {
        "recipe_id": 5,
        "name": "grilled cheese",
        "minutes": 10,
        "avg_rating": 5.0,
        "ingredients_normalized": ["bread", "butter", "cheese"],
        "steps": ["butter the bread", "grill with cheese"],
        "nutrition": {"calories": 420.0},
        "tags": ["lunch", "quick"],
    },
]


@pytest.fixture
def fake_recipes(monkeypatch):
    """Replace the real database with a fake one for testing."""
    collection = mongomock.MongoClient().db.recipes
    collection.insert_many(dict(recipe) for recipe in SAMPLE_RECIPES)
    monkeypatch.setattr(main, "recipes", collection)
    return collection


@pytest.fixture
def client(fake_recipes):
    """Create a test client for the FastAPI app without a real server."""
    with TestClient(main.app) as test_client:
        yield test_client
