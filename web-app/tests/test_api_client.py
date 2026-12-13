"""Unit tests for the recommender HTTP client."""

# Coverage 100%

from unittest.mock import Mock, patch

import pytest
import requests

from api_client import (
    RecommenderError,
    get_recommendations,
    get_recipe,
    get_shopping_list,
    search_recipes,
    get_tags,
)


def test_get_recommendations_success(monkeypatch):
    """Send a valid recommendation request."""
    monkeypatch.setenv(
        "RECOMMENDER_URL",
        "http://recommender:8000/",
    )

    payload = {
        "ingredients": ["egg"],
        "limit": 10,
    }

    expected = {
        "ingredients": ["egg"],
        "count": 0,
        "results": [],
    }

    mock_response = Mock()
    mock_response.json.return_value = expected

    with patch(
        "api_client.requests.post",
        return_value=mock_response,
    ) as mock_post:
        result = get_recommendations(payload)

    assert result == expected

    mock_post.assert_called_once_with(
        "http://recommender:8000/recommendations",
        json=payload,
        timeout=10,
    )

    mock_response.raise_for_status.assert_called_once()


def test_default_api_url(monkeypatch):
    """Use localhost when no API URL is configured."""
    monkeypatch.delenv(
        "RECOMMENDER_URL",
        raising=False,
    )

    mock_response = Mock()
    mock_response.json.return_value = {"results": []}

    payload = {"ingredients": ["egg"]}

    with patch(
        "api_client.requests.post",
        return_value=mock_response,
    ) as mock_post:
        get_recommendations(payload)

    mock_post.assert_called_once_with(
        "http://localhost:8000/recommendations",
        json=payload,
        timeout=10,
    )


def test_api_connection_error():
    """Convert connection failures into RecommenderError."""
    with patch(
        "api_client.requests.post",
        side_effect=requests.ConnectionError("Connection refused"),
    ):
        with pytest.raises(RecommenderError):
            get_recommendations({"ingredients": ["egg"]})


def test_api_http_error():
    """Convert unsuccessful HTTP responses into RecommenderError."""
    mock_response = Mock()

    mock_response.raise_for_status.side_effect = requests.HTTPError(
        "503 Service Unavailable"
    )

    with patch(
        "api_client.requests.post",
        return_value=mock_response,
    ):
        with pytest.raises(RecommenderError):
            get_recommendations({"ingredients": ["egg"]})


def test_api_invalid_json():
    """Handle responses that do not contain valid JSON."""
    mock_response = Mock()
    mock_response.json.side_effect = ValueError("Invalid JSON")

    with patch(
        "api_client.requests.post",
        return_value=mock_response,
    ):
        with pytest.raises(RecommenderError):
            get_recommendations({"ingredients": ["egg"]})


def test_api_timeout():
    """Handle requests that exceed the configured timeout."""
    with patch(
        "api_client.requests.post",
        side_effect=requests.Timeout("Request timed out"),
    ):
        with pytest.raises(RecommenderError):
            get_recommendations({"ingredients": ["egg"]})


def test_get_recipe(monkeypatch):
    """Request recipe details using the correct endpoint."""
    monkeypatch.setenv(
        "RECOMMENDER_URL",
        "http://recommender:8000",
    )

    mock_response = Mock()
    mock_response.json.return_value = {
        "recipe_id": 3,
        "name": "tomato omelette",
    }

    with patch(
        "api_client.requests.get",
        return_value=mock_response,
    ) as mock_get:
        result = get_recipe(3)

    assert result["recipe_id"] == 3

    mock_get.assert_called_once_with(
        "http://recommender:8000/recipes/3",
        timeout=10,
    )


def test_get_shopping_list(monkeypatch):
    """Send selected recipes and ingredients to the API."""
    monkeypatch.setenv(
        "RECOMMENDER_URL",
        "http://recommender:8000",
    )

    payload = {
        "recipe_ids": [1, 3],
        "have": ["egg"],
        "assume_pantry": True,
    }

    expected = {
        "recipe_count": 2,
        "items": [],
    }

    mock_response = Mock()
    mock_response.json.return_value = expected

    with patch(
        "api_client.requests.post",
        return_value=mock_response,
    ) as mock_post:
        result = get_shopping_list(payload)

    assert result == expected

    mock_post.assert_called_once_with(
        "http://recommender:8000/shopping-list",
        json=payload,
        timeout=10,
    )


def test_search_recipes(monkeypatch):
    """Send a recipe name search request."""
    monkeypatch.setenv(
        "RECOMMENDER_URL",
        "http://recommender:8000",
    )

    mock_response = Mock()
    mock_response.json.return_value = {
        "count": 0,
        "results": [],
    }

    with patch(
        "api_client.requests.get",
        return_value=mock_response,
    ) as mock_get:
        search_recipes("omelette")

    mock_get.assert_called_once_with(
        "http://recommender:8000/recipes",
        params={
            "search": "omelette",
            "limit": 20,
        },
        timeout=10,
    )


def test_get_tags(monkeypatch):
    """Retrieve popular recipe tags."""
    monkeypatch.setenv(
        "RECOMMENDER_URL",
        "http://recommender:8000",
    )

    expected = {
        "tags": [{"tag": "quick", "count": 2}],
    }

    mock_response = Mock()
    mock_response.json.return_value = expected

    with patch(
        "api_client.requests.get",
        return_value=mock_response,
    ) as mock_get:
        result = get_tags()

    assert result == expected

    mock_get.assert_called_once_with(
        "http://recommender:8000/tags",
        params={"limit": 20},
        timeout=10,
    )


@pytest.mark.parametrize(
    "api_status,expected_status",
    [
        (404, 404),
        (422, 400),
        (500, 502),
        (503, 502),
    ],
)
def test_api_error_status_mapping(
    api_status,
    expected_status,
):
    """Convert upstream HTTP status codes appropriately."""
    response = requests.Response()
    response.status_code = api_status

    mock_response = Mock()

    mock_response.raise_for_status.side_effect = requests.HTTPError(
        "HTTP error",
        response=response,
    )

    with patch(
        "api_client.requests.get",
        return_value=mock_response,
    ):
        with pytest.raises(RecommenderError) as error:
            get_recipe(3)

    assert error.value.status_code == expected_status
