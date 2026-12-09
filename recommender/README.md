# Recipe Recommender

A FastAPI service that ranks recipes by how well they match the user's ingredients.

## Run with Docker Compose

From the repository root:

    docker compose up --build

The API runs at http://localhost:8000. Interactive docs are at http://localhost:8000/docs.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | /health | process status |
| GET | /ready | database readiness (200 or 503) |
| GET | /recipes/{recipe_id} | full recipe |
| POST | /recommendations | ranked recipes with matched and missing ingredients |
| POST | /shopping-list | missing ingredients for selected recipes |
| GET | /tags | most common recipe tags |
| GET | /recipes?search=term | search recipe names |

## Settings

| Variable | Default | Meaning |
|---|---|---|
| MONGO_URI | mongodb://localhost:27017 | database address |
| MONGO_DB | recipes_app | database name |

## Tests

From the recommender folder:

    pip install -r requirements-dev.txt
    black --check .
    pylint app
    pytest --cov=app --cov-fail-under=80

## Recommendation options

POST /recommendations accepts:

| Field | Required | Meaning |
|---|---|---|
| ingredients | yes | ingredients the user has |
| max_minutes | no | maximum cooking time |
| min_rating | no | minimum average rating, 0 to 5 |
| max_calories | no | maximum calories |
| limit | no | number of results, 1 to 50, default 10 |
| assume_pantry | no | treat salt, pepper, water and similar staples as owned, default true |

POST /shopping-list also accepts assume_pantry.

## Atlas configuration and readiness

See the [root README](../README.md#run-against-mongodb-atlas) for the separate
Atlas Compose configuration. `/ready` pings MongoDB with a five-second operation
deadline and returns `503` with `Database unavailable` on a database error.
`/health` continues to report process status. Readiness does not check recipe
counts. Startup still requires database access to create indexes.
