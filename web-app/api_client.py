"""HTTP client for the recommender service."""

import os
import requests


class RecommenderError(Exception):
    """Raised when the recommender request fails."""


def get_recommendations(payload):
    """Request ranked recipes from the recommender API."""
    base_url = os.getenv(
        "RECOMMENDER_URL",
        "http://localhost:8000",
    ).rstrip("/")

    try:
        response = requests.post(
            f"{base_url}/recommendations",
            json=payload,
            timeout=10,
        )
        response.raise_for_status()
        return response.json()

    except (requests.RequestException, ValueError) as error:
        raise RecommenderError(
            "The recipe service is temporarily unavailable "
            "or could not process your request."
        ) from error
