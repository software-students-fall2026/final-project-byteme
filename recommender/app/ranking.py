"""Score and sort recipes based on how well user ingredients match the recipe ingredients."""


def score_recipe(recipe, have):
    """Calculate a match score for a recipe based on user ingredients."""
    recipe_ingredients = recipe["ingredients_normalized"]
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
        "match_score": round(score, 2),
        "matched_ingredients": matched,
        "missing_ingredients": missing,
    }


def rank_recipes(recipes, user_ingredients, limit):
    """Score every recipe and return the top matches."""
    have = set(user_ingredients)
    scored = [score_recipe(recipe, have) for recipe in recipes]
    scored.sort(
        key=lambda x: (
            -x["match_score"],
            -len(x["matched_ingredients"]),
            -x["avg_rating"],
        )
    )
    return scored[:limit]
