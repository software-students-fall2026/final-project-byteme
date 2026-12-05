"""Compile a list of missing ingredients of selected recipes."""


def create_shopping_list(recipes, have):
    """Return each ingredient still needed for the selected recipes."""
    have_set = set(have)
    need = {}
    for recipe in recipes:
        for ingredient in recipe["ingredients_normalized"]:
            if ingredient not in have_set:
                need.setdefault(ingredient, []).append(recipe["name"])
    return [{"ingredient": name, "used_in": need[name]} for name in sorted(need)]
