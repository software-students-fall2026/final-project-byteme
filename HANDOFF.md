# Project handoff and delivery status

Verified on **2026-12-16** against `main` commit `b0bf7a1`.

- The [website](https://byteme-recipes.duckdns.org/) and
  [API readiness](https://byteme-api.duckdns.org/ready) returned HTTP 200 over HTTPS.
- The [production workflow](https://github.com/software-students-fall2026/final-project-byteme/actions/runs/49670879032) passed
  app tests, image builds, integration tests, deployment-tool and proxy checks,
  deployment, and the public website/API checks. The importer workflow also passed.
- Docker Hub links for all three subsystems are in the [root README](README.md#live-site-and-images).
- The initial Atlas import loaded 30 sample recipes. Importing the full dataset
  is separate from publishing or deploying application images.
- Registration, login and saved shopping lists are implemented. Saved lists have
  unit tests; their persistence across live browser sessions still needs a final
  demo check.

Local Python 3.12 unit-test results for this revision:

| Subsystem | Tests passed | Coverage |
|---|---:|---:|
| Importer | 27 | About 99% using its workflow coverage command |
| Recommender | 61 | 100% |
| Web app | 93 | 99.62%, explicitly including `my_list.py` |

These figures describe this revision, not future changes. The web workflow's
coverage targets currently omit `my_list.py`, even though pytest runs its tests;
include it in coverage, formatting and lint targets to enforce checks in CI.

## Run modes

- `docker compose up --build`: local MongoDB, sample importer, API and web app.
- `docker-compose.production.yml`: external Atlas database, API bound to
  localhost, importer run explicitly. See the root README for commands.
- `docker-compose.deploy.yml` plus `docker-compose.https.yml`: published API and
  web images behind Caddy, with Atlas configured through the private `.env.deploy`.
  Automatic production updates use this mode; see [the automation guide](deployment/AUTOMATIC.md).
- Default recipe database/collection: `recipes_app.recipes`. Accounts are in
  `recipes_app.users`, with a unique username index, password hashes and optional
  `saved_recipe_ids`.
- 30 recipes with ratings and nutrition are bundled under `importer/sample_data`.

## API contract for the web app

Use the [live API docs](https://byteme-api.duckdns.org/docs) for request schemas.
The Flask web app uses configurable `RECOMMENDER_URL`; in Compose it calls
`http://recommender:8000` server-side. That flow does not require browser CORS.
If browser JavaScript is later changed to call the API origin directly,
coordinate CORS separately.

| Method | Route | Result |
|---|---|---|
| GET | `/health` | `200`, process is running |
| GET | `/ready` | `200` after a database ping; `503` with a generic message on database errors |
| POST | `/recommendations` | Ranked results with matched/missing ingredients and calories |
| GET | `/recipes/{recipe_id}` | Full recipe including steps, ingredients, nutrition |
| POST | `/shopping-list` | Deduplicated missing ingredients and recipes using them |
| GET | `/tags?limit=20` | Most-used tags and counts |
| GET | `/recipes?search=egg&limit=20` | Recipe name search, sorted by rating then name |

Example recommendation request body:

```json
{
  "ingredients": ["eggs", "tomatoes", "olive oil"],
  "max_minutes": 30,
  "min_rating": 4,
  "max_calories": 400,
  "assume_pantry": true,
  "limit": 10
}
```

Each result includes `recipe_id`, `name`, `minutes`, `avg_rating`, `calories`,
`match_score`, `matched_ingredients`, and `missing_ingredients`.
`calories` may be null when nutrition is missing. Empty matches return `200`
with an empty `results` list. Invalid input returns `422`.
Optional `exclude` and `tags` lists filter recommendations; all requested tags
must match. Ingredients are normalized before matching. Pantry staples are
assumed owned unless `assume_pantry` is false.

Example shopping list request body:

```json
{
  "recipe_ids": [1, 2],
  "have": ["eggs", "olive oil"],
  "assume_pantry": true
}
```

Response: `recipe_count` plus `items`, each with `ingredient` and `used_in`.
Recipe IDs come from recommendation results. Unknown IDs return `404`.
The list combines ingredient names, not quantities or measurement units.

## Saved shopping lists

The web app, rather than the recommender API, implements `/my-list` and the
`/my-list/add`, `/my-list/remove` and `/my-list/clear` POST routes. Each requires a
logged-in session. Up to 20 distinct recipe IDs are stored on the user's account;
opening the list requests current recipe details and missing ingredients from
the recommender. The selection survives logout/login, while custom pantry input
is not persisted. Keep the server's `SECRET_KEY` stable across normal releases.

## Stored data and indexes

Documents include `recipe_id`, `name`, `minutes`, `tags`, `ingredients`,
`ingredients_normalized`, `steps`, `description`, `nutrition`, `avg_rating`,
and `rating_count`. Calories are an absolute value; other nutrition values
are daily-value percentages from the source data.

The importer creates unique `recipe_id` and `ingredients_normalized` indexes.
The API creates indexes on minutes, rating, calories and tags at startup.
Credentials must permit the index setup performed by the service that uses them.

## Readiness behavior

`/health` is independent of database connectivity. `/ready` pings MongoDB with a
five-second operation deadline and returns `503` without connection details for
MongoDB errors. It does not certify that recipe data has been imported.
The API still requires database access during startup to create indexes; if
that setup fails, startup fails rather than serving requests.

## Outstanding delivery checks

- Add `my_list.py` to the web workflow's formatting, lint and coverage targets.
- Extend integration tests to cover saved-list add/remove/clear, persistence after
  logout/login, and isolation between different accounts. Existing integration
  checks cover generated shopping lists, not the new saved-list routes.
- Run that saved-list flow on the public website for the final demo.
- Confirm whether the original few-thousand-recipes target requires a full-data
  import; the 30-recipe sample supports setup/demo but is not the full dataset.
- Confirm private delivery of the real configuration to course admins through
  the approved channel. Do not add credentials or private keys to this handoff.
- Confirm database-scoped application permissions, account ownership, and who
  maintains hosting and credentials through grading. Agree on a server shutdown
  date with the team.

## Known behavior and limitations

- The CSV validator permits a missing nutrition column and records empty nutrition
  when unavailable. Decide with the team whether stricter validation is needed.
- Recipe name search searches names, not ingredient names.
- Shopping lists combine ingredient names, not quantities or measurement units.
- Automated public checks verify API behavior and the website response; they do
  not exercise browser login or saved-list persistence.
- Deployment can briefly interrupt service and has no automatic rollback. Use
  the [deployment guide](deployment/README.md) for explicit recovery.
