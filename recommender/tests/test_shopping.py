"""Tests for the shopping list functionality."""

from app.shopping import create_shopping_list

RECIPES = [
    {"name": "pancakes", "ingredients_normalized": ["butter", "egg", "flour", "milk"]},
    {"name": "omelette", "ingredients_normalized": ["cheese", "egg", "milk"]},
]


def test_create_shopping_list():
    """Create a shopping list from a list of missing ingredients."""
    shopping_list = create_shopping_list(RECIPES, have=["egg"])
    assert shopping_list == [
        {"ingredient": "butter", "used_in": ["pancakes"]},
        {"ingredient": "cheese", "used_in": ["omelette"]},
        {"ingredient": "flour", "used_in": ["pancakes"]},
        {"ingredient": "milk", "used_in": ["pancakes", "omelette"]},
    ]


def test_empty_when_have_all_ingredients():
    """Create an empty shopping list when all ingredients are already owned."""
    shopping_list = create_shopping_list(
        RECIPES[:1], have=["butter", "egg", "flour", "milk"]
    )
    assert shopping_list == []


def test_shopping_list_skips_ignored():
    """Ignored ingredients are left off the shopping list."""
    shopping_list = create_shopping_list(RECIPES[:1], have=["egg"], ignore={"butter"})
    assert [item["ingredient"] for item in shopping_list] == ["flour", "milk"]
