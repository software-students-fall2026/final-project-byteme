"""Test for ingredient normalization functionality."""

import pytest

from app.normalize import normalize_ingredient, normalize_list


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("eggs", "egg"),
        ("Tomatoes", "tomato"),
        ("berries", "berry"),
        ("leaves", "leaf"),
        ("garlic cloves", "garlic"),
        ("molasses", "molasses"),
        ("Milk", "milk"),
        ("grits", "grits"),
        ("", ""),
    ],
)
def test_normalize_ingredient(raw, expected):
    """Test the normalization of a single ingredient."""
    assert normalize_ingredient(raw) == expected


def test_normalize_list_cleans_and_removes_duplicates():
    """Test the normalization of list of ingredients."""
    assert normalize_list(["Eggs", "egg", "tomatoes", " ", ""]) == ["egg", "tomato"]
