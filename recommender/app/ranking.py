"""Score and sort recipes based on how well user ingredients match the recipe ingredients."""


def score_recipe(recipe, have, ignore=frozenset()):
    """Score a recipe, leaving out ignored ingredients the user did not list."""
    recipe_ingredients = [
        ingredient
        for ingredient in recipe["ingredients_normalized"]
        if ingredient in have or ingredient not in ignore
    ]
    matched = [ingredient for ingredient in recipe_ingredients if ingredient in have]
    missing = [
        ingredient for ingredient in recipe_ingredients if ingredient not in have
    ]
    score = len(matched) / len(recipe_ingredients) if recipe_ingredients else 0

    return {
        "recipe_id": recipe["recipe_id"],
        "name": recipe["name"],
        "minutes": recipe["minutes"],
        "avg_rating": recipe["avg_rating"],
        "calories": recipe.get("nutrition", {}).get("calories"),
        "match_score": round(score, 2),
        "matched_ingredients": matched,
        "missing_ingredients": missing,
    }


def rank_recipes(recipes, user_ingredients, limit, ignore=frozenset()):
    """Score every recipe and return the top matches."""
    have = set(user_ingredients)
    scored = [score_recipe(recipe, have, ignore) for recipe in recipes]
    scored.sort(
        key=lambda x: (
            -x["match_score"],
            -len(x["matched_ingredients"]),
            -x["avg_rating"],
        )
    )
    return scored[:limit]


def contains_any(ingredients, excluded):
    """Return True if any ingredient contains one of the excluded words, False otherwise."""
    for ingredient in ingredients:
        padded = f" {ingredient} "
        if any(f" {word} " in padded for word in excluded):
            return True
    return False
