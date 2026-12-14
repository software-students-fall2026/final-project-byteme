"""Tests for registration, login and logout."""

from unittest.mock import patch

import mongomock
import pytest
from pymongo.errors import PyMongoError
from werkzeug.security import generate_password_hash

import auth
from app import app

PASSWORD = "test-password-123"


@pytest.fixture
def users():
    """Replace the real users collection with an in-memory one."""
    collection = mongomock.MongoClient().db.users
    collection.create_index("username", unique=True)
    with patch("auth.users_collection", return_value=collection):
        yield collection


@pytest.fixture
def client():
    """Create a Flask test client."""
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def submit(client, path, username="tester", password=PASSWORD):
    """Post a username and password to a form."""
    return client.post(path, data={"username": username, "password": password})


def logged_in_user(client):
    """Return the username stored in the session."""
    with client.session_transaction() as session:
        return session.get("username")


@pytest.mark.parametrize("path", ["/register", "/login"])
def test_forms_load(client, path):
    assert client.get(path).status_code == 200


def test_register_stores_hash_and_logs_in(client, users):
    assert submit(client, "/register").status_code == 302
    assert users.find_one({"username": "tester"})["password_hash"] != PASSWORD
    assert logged_in_user(client) == "tester"


@pytest.mark.parametrize(
    "username,password", [("ab", PASSWORD), ("bad name", PASSWORD), ("tester", "short")]
)
def test_register_rejects_invalid_input(client, users, username, password):
    assert submit(client, "/register", username, password).status_code == 400
    assert users.count_documents({}) == 0


def test_register_duplicate_username(client, users):
    submit(client, "/register")
    assert submit(client, "/register", "TESTER").status_code == 409
    assert users.count_documents({}) == 1


def test_login_and_logout(client, users):
    users.insert_one(
        {"username": "tester", "password_hash": generate_password_hash(PASSWORD)}
    )
    assert submit(client, "/login").status_code == 302
    assert logged_in_user(client) == "tester"
    assert client.post("/logout").status_code == 302
    assert logged_in_user(client) is None


@pytest.mark.parametrize(
    "username,password", [("tester", "wrong-password"), ("nobody", PASSWORD)]
)
def test_login_rejects_wrong_credentials(client, users, username, password):
    users.insert_one(
        {"username": "tester", "password_hash": generate_password_hash(PASSWORD)}
    )
    assert submit(client, "/login", username, password).status_code == 401
    assert logged_in_user(client) is None


@pytest.mark.parametrize("path", ["/register", "/login"])
def test_database_error(client, path):
    with patch("auth.users_collection", side_effect=PyMongoError("down")):
        assert submit(client, path).status_code == 503


def test_users_collection_creates_unique_index():
    auth.users_collection.cache_clear()
    with patch("auth.MongoClient"):
        users_list = auth.users_collection()
    users_list.create_index.assert_called_once_with("username", unique=True)
    auth.users_collection.cache_clear()


def test_shopping_list_requires_login(client):
    response = client.post("/shopping-list", data={"recipe_ids": "1"})
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_nav_shows_login_state(client):
    assert b"Sign up" in client.get("/login").data
    with client.session_transaction() as session:
        session["username"] = "tester"
    assert b"Hi, tester" in client.get("/login").data
