from unittest.mock import MagicMock, patch

import main


def test_load_ratings_ignores_zero():
    rows = [{"recipe_id": "1", "rating": r} for r in ("5", "3", "0")]
    assert main.load_ratings(rows) == {1: (4.0, 2)}


def test_load_ratings_skips_bad_rows():
    rows = [
        {"recipe_id": "1", "rating": "5"},
        {"recipe_id": "1", "rating": "great"},
        {"recipe_id": "1", "rating": None},
        {"recipe_id": "", "rating": "4"},
        {"rating": "3"},
    ]
    assert main.load_ratings(rows) == {1: (5.0, 1)}


def test_save_nothing():
    collection = MagicMock()
    assert main.save_recipes(collection, []) == 0
    collection.bulk_write.assert_not_called()


def test_run(tmp_path, monkeypatch):
    (tmp_path / "RAW_recipes.csv").write_text(
        "id,name,minutes,ingredients,steps,tags,description\n"
        "1,toast,5,\"['bread']\",\"['cook']\",[],\n"
        "2,unrated,5,\"['egg']\",\"['cook']\",[],\n"
        "3,,5,\"['egg']\",\"['cook']\",[],\n",
        encoding="utf-8",
    )
    (tmp_path / "RAW_interactions.csv").write_text(
        "recipe_id,rating\n1,5\n", encoding="utf-8"
    )
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MIN_RATINGS", "1")
    with patch("main.MongoClient") as client:
        assert main.run() == 1
    collection = client.return_value.__getitem__.return_value.__getitem__.return_value
    collection.bulk_write.assert_called_once()
