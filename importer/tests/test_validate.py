import pytest

from validate import check_data_dir


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        check_data_dir(tmp_path)


def test_missing_column(tmp_path):
    (tmp_path / "RAW_recipes.csv").write_text("id,name\n", encoding="utf-8")
    with pytest.raises(ValueError):
        check_data_dir(tmp_path)


def test_valid_files(tmp_path):
    (tmp_path / "RAW_recipes.csv").write_text(
        "id,name,minutes,ingredients,steps\n", encoding="utf-8"
    )
    (tmp_path / "RAW_interactions.csv").write_text(
        "recipe_id,rating\n", encoding="utf-8"
    )
    check_data_dir(tmp_path)
