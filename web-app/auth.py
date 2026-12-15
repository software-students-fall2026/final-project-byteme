"""User registration, login and logout."""

import os
import re
from functools import lru_cache

from flask import Blueprint, redirect, render_template, request, session, url_for
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.security import check_password_hash, generate_password_hash

auth = Blueprint("auth", __name__)

USERNAME_PATTERN = re.compile(r"[a-z0-9_]{3,30}")
DATABASE_ERROR = "Accounts are temporarily unavailable. Please try again."


@lru_cache(maxsize=1)
def users_collection():
    """Connect to MongoDB on first use and return the users collection."""
    client = MongoClient(
        os.getenv("MONGO_URI", "mongodb://localhost:27017"),
        serverSelectionTimeoutMS=5000,
    )
    users = client[os.getenv("MONGO_DB", "recipes_app")]["users"]
    users.create_index("username", unique=True)
    return users


def show_form(mode, error=None, status=200):
    """Render the register or login form."""
    template = "register.html" if mode == "register" else "auth.html"
    return render_template(template, error=error), status


def read_credentials():
    """Read the username and password from the submitted form."""
    username = request.form.get("username", "").strip().lower()
    password = request.form.get("password", "")
    return username, password


def log_in(username):
    """Start a new session for the user."""
    session.clear()
    session["username"] = username
    return redirect(url_for("index"))


@auth.route("/register", methods=["GET", "POST"])
def register():
    """Create an account and log the user in."""
    if request.method == "GET":
        return show_form("register")

    username, password = read_credentials()

    if not USERNAME_PATTERN.fullmatch(username) or not 8 <= len(password) <= 128:
        return show_form(
            "register",
            "Use 3-30 letters, numbers or underscores, and 8-128 password characters.",
            400,
        )

    if password != request.form.get("confirm_password", ""):
        return show_form(
            "register",
            "Passwords do not match.",
            400,
        )

    try:
        users_collection().insert_one(
            {"username": username, "password_hash": generate_password_hash(password)}
        )
    except DuplicateKeyError:
        return show_form("register", "That username is already taken.", 409)
    except PyMongoError:
        return show_form("register", DATABASE_ERROR, 503)

    return log_in(username)


@auth.route("/login", methods=["GET", "POST"])
def login():
    """Check the password and log the user in."""
    if request.method == "GET":
        return show_form("login")

    username, password = read_credentials()

    try:
        user = users_collection().find_one({"username": username})
    except PyMongoError:
        return show_form("login", DATABASE_ERROR, 503)

    if not user or not check_password_hash(user["password_hash"], password):
        return show_form("login", "Wrong username or password.", 401)

    return log_in(username)


@auth.post("/logout")
def logout():
    """End the session."""
    session.clear()
    return redirect(url_for("index"))
