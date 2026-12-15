"""A saved shopping list stored in each user account."""

from flask import Blueprint, redirect, render_template, request, session, url_for
from pymongo.errors import PyMongoError

import auth
from api_client import RecommenderError, get_shopping_list

my_list = Blueprint("my_list", __name__)

MAX_RECIPES = 20
DATABASE_ERROR = "Your shopping list is unavailable. Please try again."

def error_page(message, status):
    """Render the shared error page."""
    return render_template("error.html", error=message), status


def saved_ids(username):
    """Return the recipe IDs saved on the user's account."""
    user = auth.users_collection().find_one(
        {"username": username}, {"saved_recipe_ids": 1}
    )
    return user.get("saved_recipe_ids", []) if user else []


def save_ids(username, recipe_ids):
    """Replace the user's saved recipe IDs."""
    auth.users_collection().update_one(
        {"username": username}, {"$set": {"saved_recipe_ids": recipe_ids}}
    )


@my_list.before_request
def require_login():
    """Send visitors without an account to the login page."""
    if "username" not in session:
        return redirect(url_for("auth.login"))
    return None


@my_list.get("/my-list")
def show():
    """Display the user's saved recipes as well as the ingredients to buy."""
    try:
        recipe_ids = saved_ids()
    except PyMongoError:
        return error_page(DATABASE_ERROR, 503)

    if not recipe_ids:
        return render_template("my_list.html", recipes=[], items=[])

    payload = {"recipe_ids": recipe_ids, "have": [], "assume_pantry": True}
    try:
        data = get_shopping_list(payload)
    except RecommenderError as error:
        return error_page(str(error), error.status_code)

    return render_template("my_list.html", recipes=data["recipes"], items=data["items"])


@my_list.post("/my-list/add")
def add():
    """Add one or more recipes to the saved list."""
    try:
        new_ids = [int(item) for item in request.form.getlist("recipe_ids")]
    except ValueError:
        return error_page("Invalid recipe selection.", 400)

    if not new_ids:
        return error_page("Please select at least one recipe.", 400)

    try:
        combined = list(dict.fromkeys(saved_ids() + new_ids))
        if len(combined) > MAX_RECIPES:
            return error_page(f"Your list can hold up to {MAX_RECIPES} recipes.", 400)
        save_ids(combined)
    except PyMongoError:
        return error_page(DATABASE_ERROR, 503)

    return redirect(url_for("my_list.show"))


@my_list.post("/my-list/remove")
def remove():
    """Remove one recipe from the saved list."""
    try:
        recipe_id = int(request.form.get("recipe_id", ""))
        save_ids([item for item in saved_ids() if item != recipe_id])
    except ValueError:
        return error_page("Invalid recipe selection.", 400)
    except PyMongoError:
        return error_page(DATABASE_ERROR, 503)

    return redirect(url_for("my_list.show"))


@my_list.post("/my-list/clear")
def clear():
    """Clear the user's saved recipe list."""
    try:
        save_ids([])
    except PyMongoError:
        return error_page(DATABASE_ERROR, 503)

    return redirect(url_for("my_list.show"))