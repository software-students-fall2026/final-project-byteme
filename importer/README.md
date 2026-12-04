# Recipe Importer

Cleans the Food.com recipe data and loads the best rated recipes into MongoDB.

## Run with Docker Compose

From the repository root:

    docker compose up --build

This imports the sample data. To use the full Kaggle dataset
(Food.com Recipes and User Interactions):

    RECIPE_DATA_DIR=/path/to/dataset MIN_RATINGS=5 docker compose up --build

## Settings

| Variable | Default | Meaning |
|---|---|---|
| MONGO_URI | mongodb://localhost:27017 | database address |
| MONGO_DB | recipes_app | database name |
| DATA_DIR | sample_data | folder with the CSV files |
| RECIPE_LIMIT | 5000 | maximum recipes to import |
| MIN_RATINGS | 5 | minimum ratings per recipe |

## Tests

From the importer folder:

    pip install -r requirements-dev.txt
    black --check .
    pylint *.py
    pytest --cov=. --cov-fail-under=80
