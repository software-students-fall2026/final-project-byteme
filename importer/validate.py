"""Check the input files before importing."""

import csv

REQUIRED_COLUMNS = {
    "RAW_recipes.csv": {"id", "name", "minutes", "ingredients", "steps"},
    "RAW_interactions.csv": {"recipe_id", "rating"},
}


def check_data_dir(data_dir):
    """Raise an error if a data file or one of its columns is missing."""
    for filename, required in REQUIRED_COLUMNS.items():
        path = data_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"Missing data file: {path}")
        with open(path, newline="", encoding="utf-8") as file:
            header = next(csv.reader(file), [])
        missing = required - set(header)
        if missing:
            raise ValueError(f"{filename} is missing columns: {sorted(missing)}")
