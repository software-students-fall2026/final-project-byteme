from nutrition import NUTRITION_KEYS, parse_nutrition


def test_parse_nutrition():
    result = parse_nutrition([51.5, 0, 13, 0, 2, 0, 4])
    assert list(result) == list(NUTRITION_KEYS)
    assert result["calories"] == 51.5


def test_wrong_length():
    assert parse_nutrition([1, 2]) == {}


def test_not_a_number():
    assert parse_nutrition(["x"] * 7) == {}
