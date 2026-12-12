"""Unit tests for the Flask web application."""

# Coverage 97%

from unittest.mock import patch

import pytest

from app import app, parse_ingredients
from api_client import RecommenderError


@pytest.fixture
def client():
    """Create a Flask test client."""
    app.config["TESTING"] = True

    with app.test_client() as test_client:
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
