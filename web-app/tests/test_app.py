"""Unit tests for the Flask web application."""

# Coverage 99%

from unittest.mock import patch

import pytest

from app import app, parse_ingredients
from api_client import RecommenderError


@pytest.fixture
def client():
    """Create a Flask test client with mocked popular tags."""
    app.config["TESTING"] = True

    with patch(
        "app.get_tags",
        return_value={"tags": []},
    ):
        with app.test_client() as test_client:
            with test_client.session_transaction() as session:
                session["username"] = "tester"
            yield test_client


@pytest.fixture
def sample_response():
    """Provide a sample response matching the recommender API."""
    return {
        "ingredients": ["egg", "tomato", "olive oil"],
        "count": 1,
        "results": [
            {
                "recipe_id": 3,
                "name": "tomato omelette",
                "minutes": 15,
                "avg_rating": 4.5,
                "calories": 220.0,
                "match_score": 1.0,
                "matched_ingredients": [
                    "egg",
                    "tomato",
                    "olive oil",
                ],
                "missing_ingredients": [],
            }
        ],
    }


def test_parse_ingredients():
    """Parse ingredients separated by commas and newlines."""
    raw = " eggs, tomatoes\nolive oil, , "

    assert parse_ingredients(raw) == [
        "eggs",
        "tomatoes",
        "olive oil",
    ]


def test_index(client):
    """The home page should render successfully."""
    response = client.get("/")

    assert response.status_code == 200
    assert b"What ingredients do you have?" in response.data


def test_health(client):
    """The health endpoint should report service availability."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


@pytest.mark.parametrize("ingredients", ["", "   ", ",,\n"])
def test_empty_ingredients(client, ingredients):
    """Empty ingredient input should be rejected."""
    response = client.post(
        "/recommend",
        data={"ingredients": ingredients},
    )

    assert response.status_code == 400
    assert b"Please enter at least one ingredient" in response.data


@pytest.mark.parametrize(
    "field,value",
    [
        ("max_minutes", "abc"),
        ("max_minutes", "0"),
        ("max_minutes", "-10"),
        ("min_rating", "-1"),
        ("min_rating", "6"),
        ("max_calories", "0"),
        ("max_calories", "-100"),
        ("max_calories", "inf"),
    ],
)
def test_invalid_filters(client, field, value):
    """Invalid filter values should be rejected."""
    response = client.post(
        "/recommend",
        data={
            "ingredients": "egg",
            field: value,
        },
    )

    assert response.status_code == 400
    assert b"Please enter valid filter values" in response.data


def test_recommend_success(client, sample_response):
    """Display recipes returned by the recommender."""
    with patch(
        "app.get_recommendations",
        return_value=sample_response,
    ) as mock_api:
        response = client.post(
            "/recommend",
            data={
                "ingredients": "eggs, tomatoes, olive oil",
                "assume_pantry": "on",
            },
        )

    assert response.status_code == 200
    assert b"Tomato Omelette" in response.data
    assert b"100%" in response.data
    assert b"220.0" in response.data

    mock_api.assert_called_once_with(
        {
            "ingredients": ["eggs", "tomatoes", "olive oil"],
            "assume_pantry": True,
            "limit": 10,
        }
    )


def test_recommend_with_filters(client, sample_response):
    """Convert form filters into correct API parameter types."""
    with patch(
        "app.get_recommendations",
        return_value=sample_response,
    ) as mock_api:
        response = client.post(
            "/recommend",
            data={
                "ingredients": "egg",
                "max_minutes": "30",
                "min_rating": "4.5",
                "max_calories": "400",
                "assume_pantry": "on",
            },
        )

    assert response.status_code == 200

    mock_api.assert_called_once_with(
        {
            "ingredients": ["egg"],
            "max_minutes": 30,
            "min_rating": 4.5,
            "max_calories": 400.0,
            "assume_pantry": True,
            "limit": 10,
        }
    )


def test_recommend_without_pantry(client, sample_response):
    """An unchecked pantry checkbox should produce False."""
    with patch(
        "app.get_recommendations",
        return_value=sample_response,
    ) as mock_api:
        response = client.post(
            "/recommend",
            data={"ingredients": "egg"},
        )

    assert response.status_code == 200

    mock_api.assert_called_once_with(
        {
            "ingredients": ["egg"],
            "assume_pantry": False,
            "limit": 10,
        }
    )


def test_recommend_no_results(client):
    """An empty API response should show a friendly message."""
    with patch(
        "app.get_recommendations",
        return_value={
            "ingredients": ["charcoal"],
            "count": 0,
            "results": [],
        },
    ):
        response = client.post(
            "/recommend",
            data={"ingredients": "charcoal"},
        )

    assert response.status_code == 200
    assert b"No matching recipes found" in response.data


def test_recommend_api_failure(client):
    """API failures should be handled without crashing Flask."""
    with patch(
        "app.get_recommendations",
        side_effect=RecommenderError("Service unavailable"),
    ):
        response = client.post(
            "/recommend",
            data={"ingredients": "egg"},
        )

    assert response.status_code == 502
    assert b"Service unavailable" in response.data


def test_recipe_detail_success(client):
    """Display a complete recipe returned by the API."""
    recipe = {
        "recipe_id": 3,
        "name": "tomato omelette",
        "minutes": 15,
        "avg_rating": 4.5,
        "rating_count": 10,
        "description": "A quick breakfast recipe.",
        "ingredients": ["egg", "tomato"],
        "steps": [
            "Beat the eggs.",
            "Cook the eggs with tomatoes.",
        ],
        "nutrition": {"calories": 220.0},
        "tags": ["breakfast", "quick"],
    }

    with patch(
        "app.get_recipe",
        return_value=recipe,
    ) as mock_api:
        response = client.get("/recipe/3")

    assert response.status_code == 200
    assert b"Tomato Omelette" in response.data
    assert b"Beat the eggs." in response.data
    assert b"220.0 kcal" in response.data

    mock_api.assert_called_once_with(3)


def test_recipe_detail_not_found(client):
    """Display a friendly error for an unknown recipe."""
    with patch(
        "app.get_recipe",
        side_effect=RecommenderError(
            "Recipe not found",
            404,
        ),
    ):
        response = client.get("/recipe/999")

    assert response.status_code == 404
    assert b"Recipe not found" in response.data


def test_recipe_detail_api_failure(client):
    """Handle an unavailable recommender service."""
    with patch(
        "app.get_recipe",
        side_effect=RecommenderError("Service unavailable"),
    ):
        response = client.get("/recipe/3")

    assert response.status_code == 502
    assert b"Service unavailable" in response.data


def test_shopping_list_success(client):
    """Generate a shopping list for multiple recipes."""
    api_response = {
        "recipe_count": 2,
        "items": [
            {
                "ingredient": "milk",
                "used_in": [
                    "simple pancakes",
                    "French toast",
                ],
            },
        ],
    }

    with patch(
        "app.get_shopping_list",
        return_value=api_response,
    ) as mock_api:
        response = client.post(
            "/shopping-list",
            data={
                "recipe_ids": ["1", "2"],
                "have": ["egg", "butter"],
                "assume_pantry": "true",
            },
        )

    assert response.status_code == 200
    assert b"Shopping List" in response.data
    assert b"Milk" in response.data
    assert b"simple pancakes" in response.data

    mock_api.assert_called_once_with(
        {
            "recipe_ids": [1, 2],
            "have": ["egg", "butter"],
            "assume_pantry": True,
        }
    )


def test_shopping_list_empty_selection(client):
    """Reject requests with no selected recipes."""
    response = client.post(
        "/shopping-list",
        data={},
    )

    assert response.status_code == 400
    assert b"Please select at least one recipe" in response.data


def test_shopping_list_invalid_recipe_id(client):
    """Reject non-integer recipe IDs."""
    response = client.post(
        "/shopping-list",
        data={"recipe_ids": "abc"},
    )

    assert response.status_code == 400
    assert b"Invalid recipe selection" in response.data


def test_shopping_list_too_many_recipes(client):
    """Reject more than twenty selected recipes."""
    response = client.post(
        "/shopping-list",
        data={"recipe_ids": [str(i) for i in range(1, 22)]},
    )

    assert response.status_code == 400


def test_shopping_list_no_missing_ingredients(client):
    """Display a friendly message for an empty shopping list."""
    with patch(
        "app.get_shopping_list",
        return_value={
            "recipe_count": 1,
            "items": [],
        },
    ) as mock_api:
        response = client.post(
            "/shopping-list",
            data={
                "recipe_ids": "3",
                "have": ["egg", "tomato"],
                "assume_pantry": "false",
            },
        )

    assert response.status_code == 200
    assert b"You already have all" in response.data

    mock_api.assert_called_once_with(
        {
            "recipe_ids": [3],
            "have": ["egg", "tomato"],
            "assume_pantry": False,
        }
    )


def test_shopping_list_api_failure(client):
    """Handle shopping list API failures."""
    with patch(
        "app.get_shopping_list",
        side_effect=RecommenderError("Service unavailable"),
    ):
        response = client.post(
            "/shopping-list",
            data={"recipe_ids": "3"},
        )

    assert response.status_code == 502


def test_recommend_with_exclusions_and_tags(
    client,
    sample_response,
):
    """Pass exclusions and tags to the recommender."""
    with patch(
        "app.get_recommendations",
        return_value=sample_response,
    ) as mock_api:
        response = client.post(
            "/recommend",
            data={
                "ingredients": "egg, tomato",
                "exclude": "milk, peanut",
                "tags": "breakfast, quick",
                "assume_pantry": "on",
            },
        )

    assert response.status_code == 200

    mock_api.assert_called_once_with(
        {
            "ingredients": ["egg", "tomato"],
            "exclude": ["milk", "peanut"],
            "tags": ["breakfast", "quick"],
            "assume_pantry": True,
            "limit": 10,
        }
    )


@pytest.mark.parametrize(
    "field",
    ["exclude", "tags"],
)
def test_too_many_exclusions_or_tags(client, field):
    """Reject filters containing more than twenty values."""
    response = client.post(
        "/recommend",
        data={
            "ingredients": "egg",
            field: ",".join(str(i) for i in range(21)),
        },
    )

    assert response.status_code == 400
    assert b"no more than 20" in response.data


def test_popular_tags(client):
    """Display popular tags on the home page."""
    with patch(
        "app.get_tags",
        return_value={
            "tags": [
                {
                    "tag": "vegetarian",
                    "count": 3,
                },
            ],
        },
    ):
        response = client.get("/")

    assert response.status_code == 200
    assert b"vegetarian (3)" in response.data


def test_popular_tags_api_failure(client):
    """The home page remains available when tags cannot be loaded."""
    with patch(
        "app.get_tags",
        side_effect=RecommenderError("Service unavailable"),
    ):
        response = client.get("/")

    assert response.status_code == 200
    assert b"What ingredients do you have?" in response.data


def test_search_success(client):
    """Display recipes matching the search term."""
    api_response = {
        "search": "omelette",
        "count": 1,
        "results": [
            {
                "recipe_id": 3,
                "name": "tomato omelette",
                "minutes": 15,
                "avg_rating": 4.5,
            },
        ],
    }

    with patch(
        "app.search_recipes",
        return_value=api_response,
    ) as mock_api:
        response = client.get(
            "/search",
            query_string={"q": "omelette"},
        )

    assert response.status_code == 200
    assert b"Tomato Omelette" in response.data

    mock_api.assert_called_once_with("omelette")


@pytest.mark.parametrize(
    "query",
    ["", "   ", "a" * 101],
)
def test_search_invalid_input(client, query):
    """Reject empty or excessively long search terms."""
    response = client.get(
        "/search",
        query_string={"q": query},
    )

    assert response.status_code == 400


def test_search_no_results(client):
    """Display a message when no recipes match."""
    with patch(
        "app.search_recipes",
        return_value={
            "search": "zzzzz",
            "count": 0,
            "results": [],
        },
    ):
        response = client.get(
            "/search",
            query_string={"q": "zzzzz"},
        )

    assert response.status_code == 200
    assert b"No recipes found" in response.data


def test_search_api_failure(client):
    """Handle search API failures."""
    with patch(
        "app.search_recipes",
        side_effect=RecommenderError("Service unavailable"),
    ):
        response = client.get(
            "/search",
            query_string={"q": "egg"},
        )

    assert response.status_code == 502
