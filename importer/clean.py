"""Cleaning rules for the Food.com recipe data."""

import ast
from nutrition import parse_nutrition

MAX_MINUTES = 24 * 60

KEEP = {"molasses", "grits", "swiss"}
IRREGULAR = {
    "leaves": "leaf",
    "halves": "half",
    "loaves": "loaf",
    "cookies": "cookie",
    "brownies": "brownie",
    "pies": "pie",
    "chilies": "chili",
}
ALIASES = {"garlic clove": "garlic", "all-purpose flour": "flour"}


def singular(word):
    """Return the singular form of an English ingredient word."""
    if word in KEEP:
        return word
    if word in IRREGULAR:
        return IRREGULAR[word]
    if len(word) <= 3:
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("oes", "ches", "shes", "sses")):
        return word[:-2]
    if word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("s"):
        return word[:-1]
    return word


def normalize_ingredient(name):
    """Lowercase, tidy spaces, singularize and apply aliases."""
    words = name.lower().split()
    if not words:
        return ""
    words[-1] = singular(words[-1])
    text = " ".join(words)
    return ALIASES.get(text, text)


def parse_list(text):
    """Parse a list stored as text, returning [] if it is invalid."""
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return []
    return value if isinstance(value, list) else []


def clean_recipe(row):
    """Turn a CSV row into a recipe document, or None if unusable."""
    name = " ".join((row.get("name") or "").split())
    try:
        recipe_id = int(row["id"])
        minutes = int(row["minutes"])
    except (KeyError, ValueError):
        return None
    ingredients = parse_list(row.get("ingredients", ""))
    steps = parse_list(row.get("steps", ""))
    if not name or not ingredients or not steps:
        return None
    if not 0 < minutes <= MAX_MINUTES:
        return None
    normalized = sorted({normalize_ingredient(item) for item in ingredients} - {""})
    return {
        "recipe_id": recipe_id,
        "name": name,
        "minutes": minutes,
        "tags": parse_list(row.get("tags", "")),
        "ingredients": ingredients,
        "ingredients_normalized": normalized,
        "steps": steps,
        "description": (row.get("description") or "").strip(),
        "nutrition": parse_nutrition(parse_list(row.get("nutrition", ""))),
    }
