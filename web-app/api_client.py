"""HTTP client for the recommender service."""

import os
import requests


class RecommenderError(Exception):
    """Raised when the recommender request fails."""

    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.status_code = status_code


def _request(method, endpoint, **kwargs):
    """Send an HTTP request to the recommender service."""
    base_url = os.getenv(
        "RECOMMENDER_URL",
        "http://localhost:8000",
    ).rstrip("/")

    url = f"{base_url}{endpoint}"

    try:
        if method == "GET":
            response = requests.get(url, timeout=10, **kwargs)
        else:
            response = requests.post(url, timeout=10, **kwargs)

        response.raise_for_status()
        return response.json()

    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else 502

        if status == 404:
            raise RecommenderError(
                "The requested recipe could not be found.",
                404,
            ) from error

        if status == 422:
            raise RecommenderError(
                "The recipe service rejected the input.",
                400,
            ) from error

        raise RecommenderError(
            "The recipe service is temporarily unavailable.",
            502,
        ) from error

    except (requests.RequestException, ValueError) as error:
        raise RecommenderError(
            "The recipe service is temporarily unavailable "
            "or could not process your request."
        ) from error


def get_recommendations(payload):
    """Request ranked recipes from the recommender API."""
    return _request(
        "POST",
        "/recommendations",
        json=payload,
    )


def get_recipe(recipe_id):
    """Retrieve the full details of a recipe."""
    return _request(
        "GET",
        f"/recipes/{recipe_id}",
    )


def get_shopping_list(payload):
    """Generate a shopping list for selected recipes."""
    return _request(
        "POST",
        "/shopping-list",
        json=payload,
    )


def search_recipes(search, limit=20):
    """Search recipes by name."""
    return _request(
        "GET",
        "/recipes",
        params={
            "search": search,
            "limit": limit,
        },
    )


def get_tags(limit=20):
    """Retrieve the most common recipe tags."""
    return _request(
        "GET",
        "/tags",
        params={"limit": limit},
    )
