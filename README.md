# ByteMe Recipe Finder

[![Importer CI/CD](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/importer.yml/badge.svg)](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/importer.yml)
[![Recommender CI/CD](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/recommender.yml/badge.svg)](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/recommender.yml)
[![Web App CI/CD](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/web-app.yml/badge.svg)](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/web-app.yml)
[![Application Integration](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/integration.yml/badge.svg)](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/integration.yml)
[![Production Deployment](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/production-deploy.yml/badge.svg)](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/production-deploy.yml)

Find recipes using ingredients you already have, filter by cooking time, rating,
and calories, and combine missing ingredients into a shopping list.

## Live site and images

- Web app: https://byteme-recipes.duckdns.org/
- API: https://byteme-api.duckdns.org/ (documentation at `/docs`)
- Docker Hub images:
  - [byteme-importer](https://hub.docker.com/r/tracywang0904/byteme-importer)
  - [byteme-recommender](https://hub.docker.com/r/tracywang0904/byteme-recommender)
  - [byteme-web-app](https://hub.docker.com/r/tracywang0904/byteme-web-app)

## Components and current status

| Component | Purpose | Status |
|---|---|---|
| [Importer](importer/README.md) | Clean CSV data, calculate ratings, load recipes and nutrition | Implemented |
| MongoDB | Store recipe documents and search indexes | Local container or external Atlas cluster |
| [Recommender](recommender/README.md) | Rank recipes and build shopping lists through a Python API | Implemented |
| Web app | Ingredient input, results, recipe details, shopping list pages | Implemented |
| DigitalOcean deployment | Run the API and web app online | Live, with automatic deployment from `main` ([details](deployment/AUTOMATIC.md)) |


The API documentation at `/docs` is available for development. See [HANDOFF.md](HANDOFF.md) for the API contract and remaining delivery checks.

## Team

- [Tracy](https://github.com/TracyWang0904): importer, sample data, local environment and Part 1 packaging.
- [Emma](https://github.com/emma6594): recommendation API and shopping list logic.
- [Jingjing](https://github.com/JingjingWang129): web application.
- [Uuree](https://github.com/Uuriii1003): deployment and project documentation.

## Run locally with sample data

Install Git and Docker with the Compose plugin (Docker Desktop includes it).
Start Docker, clone this repository, and open a terminal at the repository root.
Copy `env.example` to `.env`, or create `.env` from its contents in your editor.
If you already have a private `.env`, preserve it rather than overwriting it.

```sh
docker compose up --build
```

This starts MongoDB, imports 30 bundled recipes with nutrition, and starts the
API and web app after the import succeeds. The default Compose file always uses its local
MongoDB container, even if `.env` contains an Atlas `MONGO_URI`.

- API: http://localhost:8000
- Interactive API documentation: http://localhost:8000/docs
- Process health: http://localhost:8000/health
- Database readiness: http://localhost:8000/ready
- Web app: http://localhost:5001

Check services with `docker compose ps -a`. The importer should finish with exit
code 0. The recommender and web app should become healthy. Stop with `docker compose down`;
the MongoDB named volume retains the recipes.

## Web App

The web app is a Flask site that calls the recommender API for recipes and stores user accounts in MongoDB.

### Functionalities

- **Find recipes by ingredients**: enter what you have, optionally filter by cooking time, calories, excluded ingredients, minimum rating, and tags. Results will show a match percentage as well as ingredients you have and are missing.
- **Search by name**: find a recipe by its name.
- **View recipe details**: ingredients, steps, nutrition, and tags.
- **Make a shopping list**: select recipes from the results, or use **Add to Shopping List** on a recipe page. The list combines missing ingredients, can skip ones you already own or common pantry staples, and links back to each selected recipe.
- **Sign up or log in**: an account is required to make a shopping list.

### Run It

`docker compose up --build` from the repository root starts the web app as well as everything else. Open **http://localhost:5001**.


## Run against MongoDB Atlas

Use the standalone `docker-compose.production.yml` instead of the default file.
It runs no local MongoDB and does not run the importer automatically. This is
a manual way to run against Atlas. The live site is already deployed on DigitalOcean (see above).

1. Create an Atlas cluster and database user. Allow your computer's public IP
   in Atlas Network Access. Later, allow the deployment server's IP too.
2. Copy `env.production.example` to `.env.production` at the repository root.
3. Set `MONGO_URI` to your private Atlas connection string and keep
   `MONGO_DB=recipes_app`. URL-encode special characters in the username/password.
   The sample URI uses single quotes so Compose will not expand dollar signs.
4. Prefer database-specific permissions for application credentials; do not use
   an Atlas administrator as the long-term application user.

Existing setup: if your working Atlas URI is already in `.env`, use
`--env-file .env` instead of `--env-file .env.production` in the commands below.
The private file is not read by Python directly; Compose passes the variables.

Build and test connectivity without importing data:

```sh
docker compose --env-file .env.production -f docker-compose.production.yml build
docker compose --env-file .env.production -f docker-compose.production.yml run --rm --no-deps recommender python -c 'import os; from pymongo import MongoClient; c=MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=5000); print(c.admin.command("ping")); c.close()'
```

A successful ping contains `ok: 1`. Once ready to write sample recipes into Atlas,
run the importer explicitly, then start the API:

```sh
docker compose --env-file .env.production -f docker-compose.production.yml run --rm --build importer
docker compose --env-file .env.production -f docker-compose.production.yml up -d --build recommender
```

The API is accessible only at `http://127.0.0.1:8000` on the host by default.
Check `/ready` and try requests through `/docs`. Stop with:

```sh
docker compose --env-file .env.production -f docker-compose.production.yml down
```

These commands do not delete Atlas data. Avoid sharing rendered Compose config:
it can contain credentials. `.env` and `.env.*` are ignored by Git; example files
contain placeholders only.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `MONGO_URI` | Required by Atlas Compose; fixed local URI in default Compose | MongoDB connection string for recipes and web app accounts |
| `MONGO_DB` | `recipes_app` | Database name |
| `RECIPE_DATA_DIR` | `./importer/sample_data` | Host directory containing both CSV files |
| `MIN_RATINGS` | `1` in Compose | Minimum rating count; use `5` for full data |
| `RECIPE_LIMIT` | `5000` | Maximum number of selected recipes |
| `DATA_DIR` | `/data` inside Compose importer | Container path to CSV files |
| `API_PORT` | `8000` in Atlas Compose | Localhost port for the Atlas-backed API |
| `RECOMMENDER_URL` | `http://recommender:8000` in Compose | Address the web app uses to reach the API |
| `SECRET_KEY` | Development value in local Compose; required for deployment | Signs web app login sessions. Generate with `python3 -c "import secrets; print(secrets.token_hex(32))"` |

## Import the full dataset

Download the Food.com Recipes and User Interactions dataset separately. Set
`RECIPE_DATA_DIR` to the folder containing `RAW_recipes.csv` and
`RAW_interactions.csv`, and `MIN_RATINGS=5` in the chosen environment file.
Then rerun the importer for that environment. For local MongoDB:

```sh
docker compose run --rm --build importer
```

For Atlas, use the explicit Atlas importer command above. The importer cleans
recipes, sorts by average rating and rating count, and upserts by unique
`recipe_id`, so rerunning updates existing recipes. It does not delete recipes
from previous imports when the selection or limit changes. Nutrition is stored
when valid; the current CSV validator does not require the nutrition column.

## Tests and lint

Use Python 3.12 in separate virtual environments for each service. From each
service directory, install its `requirements-dev.txt`, then run:

```sh
black --check .
```

Importer, from `importer/`:

```sh
pylint *.py
pytest --cov=. --cov-report=term-missing --cov-fail-under=80
```

Recommender, from `recommender/`:

```sh
pylint app
pytest --cov=app --cov-report=term-missing --cov-fail-under=80
```

The recommender tests use mock databases; they do not need Atlas credentials.

Web App, from `web-app/`:

```sh
pylint *.py
pytest --cov=. --cov-report=term-missing --cov-fail-under=80
```

The web app tests mock the recommender API and use an in-memory database, so they do not need running services.

## API smoke test

After importing recipes and starting the API, verify the complete recommendation,
recipe-detail and shopping-list flow from the repository root:

```sh
python3 tools/smoke_test.py
```

The tool also accepts an API URL, custom ingredients and a per-request timeout.
See [tools/README.md](tools/README.md) for options, exit codes and standalone tests.
It uses no database credentials and does not change application data.

## Application integration workflow

The [application integration checks](integration/README.md) build MongoDB,
importer, recommender and web containers. They exercise the complete web form,
results, details and shopping-list flow, plus filters, search and error pages.
They also validate sample records/indexes, verify repeat imports, and check that
the web app handles an API outage and recovers afterward.
They use disposable local data, need no cloud credentials, and publish no host
ports. Container logs and snapshots are retained as workflow artifacts for
troubleshooting. See the integration guide for matching local commands.

## CI/CD and deployment

The importer, recommender, and web app workflows run Black, Pylint, coverage checks and Docker builds for pull requests to `main`/`master`. Images are published to Docker Hub using the `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` GitHub Secrets.

The **Production Deployment** workflow runs on every push to `main`. After the images are published and the integration and deployment-tool checks pass, it deploys the new images to the DigitalOcean server over SSH. See [deployment/AUTOMATIC.md](deployment/AUTOMATIC.md) for the setup. Real configuration values are not in this repository; they are provided privately to course admins.

## Deploy published web app and recommender images

The [deployment guide](deployment/README.md) describes the image-only Compose
configuration and tested deployment command. Select both releases with `--image`
and `--web-image`. It validates private settings, pulls both images before
startup, connects the web app to the API internally, and waits for both health
checks. Use its dry-run mode before changing containers. The automatic deployment runs this same command on the server.

## Optional production HTTPS routing

The [HTTPS guide](deployment/HTTPS.md) configures Caddy in front of the web app
and API with separate hostnames. Enable it with `tools/deploy.py --https` after
setting up a server, DNS and the required environment variables. The included
TLS tests use an isolated private CA; real public HTTPS must still be verified
on the deployment host.