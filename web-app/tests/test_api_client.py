"""Unit tests for the recommender HTTP client."""

# Coverage 100%

from unittest.mock import Mock, patch

import pytest
import requests

from api_client import RecommenderError, get_recommendations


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
