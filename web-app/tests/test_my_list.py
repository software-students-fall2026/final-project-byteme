"""Tests for the saved shopping list."""

from unittest.mock import patch

import mongomock
import pytest
from pymongo.errors import PyMongoError

from api_client import RecommenderError
from app import app

SHOPPING_LIST = {
    "recipes": [
        {"recipe_id": 1, "name": "tomato omelette"},
        {"recipe_id": 2, "name": "pasta salad"},
    ],
    "items": [{"ingredient": "egg", "used_in": ["tomato omelette"]}],
}


@pytest.fixture
def users():
    """Replace the real users collection with an in-memory one."""
    collection = mongomock.MongoClient().db.users
    collection.insert_one({"username": "tester"})
    with patch("auth.users_collection", return_value=collection):
        yield collection


@pytest.fixture
def client(users):
    """Create a Flask test client that is logged in as the test user."""
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        with test_client.session_transaction() as session:
            session["username"] = "tester"
        yield test_client


def saved(users):
    """Return the recipe IDs saved for the test user."""
    return users.find_one({"username": "tester"}).get("saved_recipe_ids", [])


def set_saved(users, recipe_ids):
    """Store recipe IDs for the test user."""
    users.update_one({"username": "tester"}, {"$set": {"saved_recipe_ids": recipe_ids}})


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/my-list"),
        ("post", "/my-list/add"),
        ("post", "/my-list/remove"),
        ("post", "/my-list/clear"),
    ],
)
def test_requires_login(method, path):
    """Visitors who are not logged in are sent to the login page."""
    app.config["TESTING"] = True
    with app.test_client() as anonymous:
        response = anonymous.open(path, method=method)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_show_empty_list(client):
    """An empty list does not call the recommender."""
    with patch("my_list.get_shopping_list") as mock_list:
        response = client.get("/my-list")

    assert response.status_code == 200
    assert b"Your shopping list is empty" in response.data
    mock_list.assert_not_called()


def test_show_saved_recipes_and_items(client, users):
    """Saved recipes and the ingredients to buy are displayed."""
    set_saved(users, [1, 2])

    with patch("my_list.get_shopping_list", return_value=SHOPPING_LIST) as mock_list:
        response = client.get("/my-list")

    assert response.status_code == 200
    assert b"Tomato Omelette" in response.data
    assert b"Pasta Salad" in response.data
    assert b"Egg" in response.data
    mock_list.assert_called_once_with(
        {"recipe_ids": [1, 2], "have": [], "assume_pantry": True}
    )


def test_show_with_nothing_to_buy(client, users):
    """A saved list with no missing ingredients shows a message."""
    set_saved(users, [1])
    data = {"recipes": SHOPPING_LIST["recipes"][:1], "items": []}

    with patch("my_list.get_shopping_list", return_value=data):
        response = client.get("/my-list")

    assert response.status_code == 200
    assert b"You have no ingredients to buy" in response.data


def test_show_recommender_error(client, users):
    """A recommender failure shows an error page."""
    set_saved(users, [1])

    with patch(
        "my_list.get_shopping_list",
        side_effect=RecommenderError("Recommender is down", 502),
    ):
        response = client.get("/my-list")

    assert response.status_code == 502
    assert b"Recommender is down" in response.data


def test_show_database_error(client):
    """A database failure shows a temporary error."""
    with patch("my_list.saved_ids", side_effect=PyMongoError):
        response = client.get("/my-list")

    assert response.status_code == 503


def test_add_saves_recipes(client, users):
    """Added recipes are stored and the user is sent to the list."""
    response = client.post("/my-list/add", data={"recipe_ids": ["1", "2"]})

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/my-list")
    assert saved(users) == [1, 2]


def test_add_skips_duplicates(client, users):
    """Recipes already saved are not added twice."""
    set_saved(users, [1])

    client.post("/my-list/add", data={"recipe_ids": ["1", "3"]})

    assert saved(users) == [1, 3]


def test_add_rejects_invalid_ids(client, users):
    """Non-numeric recipe IDs are rejected."""
    response = client.post("/my-list/add", data={"recipe_ids": ["abc"]})

    assert response.status_code == 400
    assert saved(users) == []


def test_add_requires_a_selection(client, users):
    """Adding without selecting a recipe is rejected."""
    response = client.post("/my-list/add")

    assert response.status_code == 400
    assert saved(users) == []


def test_add_rejects_too_many_recipes(client, users):
    """The list cannot hold more than 20 recipes."""
    set_saved(users, list(range(1, 21)))

    response = client.post("/my-list/add", data={"recipe_ids": ["21"]})

    assert response.status_code == 400
    assert b"up to 20 recipes" in response.data
    assert saved(users) == list(range(1, 21))


def test_add_database_error(client):
    """A database failure while adding shows a temporary error."""
    with patch("my_list.saved_ids", side_effect=PyMongoError):
        response = client.post("/my-list/add", data={"recipe_ids": ["1"]})

    assert response.status_code == 503


def test_remove_deletes_one_recipe(client, users):
    """Only the chosen recipe is removed."""
    set_saved(users, [1, 2])

    response = client.post("/my-list/remove", data={"recipe_id": "1"})

    assert response.status_code == 302
    assert saved(users) == [2]


@pytest.mark.parametrize("data", [{"recipe_id": "abc"}, {}])
def test_remove_rejects_invalid_id(client, users, data):
    """A missing or non-numeric recipe ID is rejected."""
    set_saved(users, [1])

    response = client.post("/my-list/remove", data=data)

    assert response.status_code == 400
    assert saved(users) == [1]


def test_remove_database_error(client):
    """A database failure while removing shows a temporary error."""
    with patch("my_list.saved_ids", side_effect=PyMongoError):
        response = client.post("/my-list/remove", data={"recipe_id": "1"})

    assert response.status_code == 503


def test_clear_empties_list(client, users):
    """Clearing removes every saved recipe."""
    set_saved(users, [1, 2])

    response = client.post("/my-list/clear")

    assert response.status_code == 302
    assert saved(users) == []


def test_clear_database_error(client):
    """A database failure while clearing shows a temporary error."""
    with patch("my_list.save_ids", side_effect=PyMongoError):
        response = client.post("/my-list/clear")

    assert response.status_code == 503
