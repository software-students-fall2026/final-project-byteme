# ByteMe Recipe Finder

[![Importer CI/CD](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/importer.yml/badge.svg)](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/importer.yml)
[![Recommender CI/CD](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/recommender.yml/badge.svg)](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/recommender.yml)
[![Application Integration](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/integration.yml/badge.svg)](https://github.com/software-students-fall2026/final-project-byteme/actions/workflows/integration.yml)

Find recipes using ingredients you already have, filter by cooking time, rating,
and calories, and combine missing ingredients into a shopping list.

## Components and current status

| Component | Purpose | Status |
|---|---|---|
| [Importer](importer/README.md) | Clean CSV data, calculate ratings, load recipes and nutrition | Implemented |
| MongoDB | Store recipe documents and search indexes | Local container or external Atlas cluster |
| [Recommender](recommender/README.md) | Rank recipes and build shopping lists through a Python API | Implemented |
| Web app | Ingredient input, results, recipe details, shopping list pages | Pending integration into this checkout |
| DigitalOcean deployment | Run the API and web app online | Pending |
| `SECRET_KEY` | Local-only value in default Compose; required for deployment | Signs web app login sessions |

The API documentation at `/docs` is available for development; the planned web
app has not yet been added. See [HANDOFF.md](HANDOFF.md) for the API contract and
remaining delivery checks.

## Team

- Tracy: importer, sample data, local environment and Part 1 packaging.
- Emma: recommendation API and shopping list logic.
- Jingjing: web application.
- Uuree: deployment and project documentation.

Before submission, add each teammate's verified GitHub profile link here.

## Run locally with sample data

Install Git and Docker with the Compose plugin (Docker Desktop includes it).
Start Docker, clone this repository, and open a terminal at the repository root.
Copy `env.example` to `.env`, or create `.env` from its contents in your editor.
If you already have a private `.env`, preserve it rather than overwriting it.

```sh
docker compose up --build
```

This starts MongoDB, imports 30 bundled recipes with nutrition, and starts the
API after the import succeeds. The default Compose file always uses its local
MongoDB container, even if `.env` contains an Atlas `MONGO_URI`.

- API: http://localhost:8000
- Interactive API documentation: http://localhost:8000/docs
- Process health: http://localhost:8000/health
- Database readiness: http://localhost:8000/ready

Check services with `docker compose ps -a`. The importer should finish with exit
code 0. The recommender should become healthy. Stop with `docker compose down`;
the MongoDB named volume retains the recipes.

## Run against MongoDB Atlas

Use the standalone `docker-compose.production.yml` instead of the default file.
It runs no local MongoDB and does not run the importer automatically. This is
preparation for deployment; it does not create a DigitalOcean server or public
website, configure HTTPS, or deploy the future web app.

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
| `MONGO_URI` | Required by Atlas Compose; fixed local URI in default Compose | MongoDB connection string |
| `MONGO_DB` | `recipes_app` | Database name |
| `RECIPE_DATA_DIR` | `./importer/sample_data` | Host directory containing both CSV files |
| `MIN_RATINGS` | `1` in Compose | Minimum rating count; use `5` for full data |
| `RECIPE_LIMIT` | `5000` | Maximum number of selected recipes |
| `DATA_DIR` | `/data` inside Compose importer | Container path to CSV files |
| `API_PORT` | `8000` in Atlas Compose | Localhost port for the Atlas-backed API |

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

Use Python 3.12 in separate virtual environments for the two services. From each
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

## CI/CD and delivery remaining

The importer and recommender workflows run Black, Pylint, coverage checks and
Docker builds for pushes and pull requests to `main`/`master`. Image publishing
runs on pushes, using `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` GitHub Secrets.
The configured image names are `<DOCKERHUB_USERNAME>/byteme-importer:latest` and
`<DOCKERHUB_USERNAME>/byteme-recommender:latest`.

Still to complete before submission:

- Verify successful workflow runs and published images; add actual Docker Hub links.
- Add the web app, its tests (at least 80% coverage), Dockerfile, Compose service,
  and workflow badge.
- Provision DigitalOcean after agreeing on cost; configure HTTPS and service routing.
- Add automated deployment after successful main-branch builds and store
  deployment credentials in GitHub Secrets.
- Add the live URL and verified teammate GitHub links.
- Verify the full user flow and provide real configuration privately to course
  admins through the required course channel.

## Deploy published web app and recommender images

The [deployment guide](deployment/README.md) describes the image-only Compose
configuration and tested deployment command. Select both releases with `--image`
and `--web-image`. It validates private settings, pulls both images before
startup, connects the web app to the API internally, and waits for both health
checks. Use its dry-run mode before changing containers. Hosting, public HTTPS,
and automatic remote deployment still need setup.

## Optional production HTTPS routing

The [HTTPS guide](deployment/HTTPS.md) configures Caddy in front of the web app
and API with separate hostnames. Enable it with `tools/deploy.py --https` after
setting up a server, DNS and the required environment variables. The included
TLS tests use an isolated private CA; real public HTTPS must still be verified
on the deployment host.
