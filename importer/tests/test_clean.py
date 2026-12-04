import pytest

from clean import clean_recipe, normalize_ingredient, parse_list

ROW = {
    "id": "1",
    "name": "egg   toast",
    "minutes": "10",
    "ingredients": "['Eggs', 'bread']",
    "steps": "['cook']",
    "tags": "['easy']",
    "description": " good ",
}


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Eggs", "egg"),
        ("tomatoes", "tomato"),
        ("berries", "berry"),
        ("bay leaves", "bay leaf"),
        ("garlic cloves", "garlic"),
        ("molasses", "molasses"),
        ("asparagus", "asparagus"),
        ("peas", "pea"),
        ("oil", "oil"),
        ("rice", "rice"),
        ("  ", ""),
    ],
)
def test_normalize_ingredient(raw, expected):
    assert normalize_ingredient(raw) == expected


def test_parse_list_invalid():
    assert parse_list("not a list [") == []
    assert parse_list("'text'") == []


def test_clean_recipe():
    recipe = clean_recipe(ROW)
    assert recipe["name"] == "egg toast"
    assert recipe["ingredients_normalized"] == ["bread", "egg"]
    assert recipe["description"] == "good"


@pytest.mark.parametrize(
    "change",
    [{"name": ""}, {"minutes": "0"}, {"minutes": "x"}, {"ingredients": "[]"}],
)
def test_clean_recipe_rejects(change):
    assert clean_recipe({**ROW, **change}) is None
