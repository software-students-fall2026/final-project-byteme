# Part 1 handoff and deployment preparation

This records the implementation in the local checkout. It does not certify that
cloud deployment, GitHub Actions runs, or Docker Hub publication are complete.

## Run modes

- `docker compose up --build`: local MongoDB, sample importer, then API.
- `docker-compose.production.yml`: external Atlas database, API bound to
  localhost, importer run explicitly. See the root README for commands.
- Default database/collection: `recipes_app.recipes`.
- Five recipes with ratings and nutrition are bundled under `importer/sample_data`.

## API contract for the web app

Use the API's `/docs` for the complete request schemas. The web app should make
its backend API address configurable. If browser JavaScript calls a different
origin directly, coordinate CORS configuration; no CORS policy is added yet.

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

## Checks to finish with the team

- Confirm importer and recommender coverage is at least 80% and workflows pass.
- Verify a real local import twice leaves no duplicate recipe IDs.
- Verify image publication and add actual Docker Hub links to the README.
- Have Tracy/Emma review this API and data handoff before marking Part 1 complete.
- Decide whether nutrition columns should be mandatory; current validation permits
  missing nutrition and records an empty nutrition dictionary.
- Recipe name search does not yet search ingredient names.
- Add the web app with configurable API routing, tests, packaging and CI/CD.
- Provision DigitalOcean, configure HTTPS, database network access, deployment
  credentials, deployment automation and end-to-end verification.
- Replace long-term administrator credentials with database-scoped application
  credentials before delivery, and send real configuration privately to admins.
