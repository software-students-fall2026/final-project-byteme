"""Tests for recipe scoring and ranking."""

from app.ranking import contains_any, rank_recipes, score_recipe


def make_recipe(recipe_id, ingredients, rating=4.0):
    """Create a recipe dictionary for testing purposes."""
    return {
        "recipe_id": recipe_id,
        "name": f"recipe {recipe_id}",
        "minutes": 10,
        "avg_rating": rating,
        "ingredients_normalized": ingredients,
    }


def test_score_recipe():
    """A recipe is split into matched and missing ingredients and scored."""
    result = score_recipe(make_recipe(1, ["egg", "milk"]), ["egg"])
    assert result["match_score"] == 0.5
    assert result["matched_ingredients"] == ["egg"]
    assert result["missing_ingredients"] == ["milk"]


def test_score_recipe_no_ingredients():
    """A recipe with no ingredients is scored 0 instantly."""
    recipe = make_recipe(1, [])
    score = score_recipe(recipe, {"egg"})
    assert score["match_score"] == 0


def test_rank_by_score_then_matches_then_rating():
    """Ties on score are broken by matched count, then by rating."""
    recipes = [
        make_recipe(1, ["egg", "x"]),
        make_recipe(2, ["egg", "milk", "x", "y"]),
        make_recipe(3, ["egg"], rating=3.0),
        make_recipe(4, ["egg"], rating=5.0),
    ]
    ranked = rank_recipes(recipes, ["egg", "milk"], limit=10)
    assert [r["recipe_id"] for r in ranked] == [4, 3, 2, 1]


def test_rank_respects_limit():
    """Ranking respects the specified limit."""
    recipes = [make_recipe(i, ["egg"]) for i in range(5)]
    ranked = rank_recipes(recipes, ["egg"], limit=2)
    assert len(ranked) == 2


def test_score_ignores_pantry_staples():
    """Ignored staples are left out of the score and the missing list."""
    recipe = make_recipe(1, ["egg", "salt", "water"])
    result = score_recipe(recipe, {"egg"}, ignore={"salt", "water"})
    assert result["match_score"] == 1.0
    assert result["missing_ingredients"] == []


def test_listed_staple_still_matches():
    """A staple the user listed still counts as matched."""
    recipe = make_recipe(1, ["egg", "salt"])
    result = score_recipe(recipe, {"egg", "salt"}, ignore={"salt"})
    assert result["matched_ingredients"] == ["egg", "salt"]


def test_score_without_nutrition():
    """A recipe without nutrition data has no calories."""
    result = score_recipe(make_recipe(1, ["egg"]), {"egg"})
    assert result["calories"] is None


def test_contains_any_whole_word_matches():
    """An excluded word inside a larger ingredient is found."""
    assert contains_any(["peanut butter", "salt"], ["peanut"])


def test_contains_ignores_partial_word_matches():
    """An excluded word that is part of a larger ingredient is ignored."""
    assert not contains_any(["nutmeg"], ["nut"])


def test_contains_any_no_matches():
    """An ingredient list with no excluded words is not skipped."""
    assert not contains_any(["egg"], [])
