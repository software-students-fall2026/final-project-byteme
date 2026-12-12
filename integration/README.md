# Backend integration checks

The `Backend Integration` workflow tests the real MongoDB, importer and
recommender containers together on pushes to `main`/`master` and all pull requests
(including stacked PRs targeting a feature branch).
It can also be started manually from GitHub Actions after the workflow is on the
default branch. It builds locally and needs no Docker Hub, Atlas, or deployment
secrets. It does not publish images or deploy services.

## What it verifies

1. The smoke-tool unit and HTTP tests pass on Python 3.12.
2. MongoDB becomes healthy, the sample importer completes, and the API becomes ready.
3. The smoke tool checks health, readiness, recommendations, recipe details, and
   shopping-list consistency against the actual API and database.
4. The collection contains exactly the five bundled sample recipes, with names,
   cooking times, ratings, normalized ingredients, steps and calories. The unique
   recipe ID index and ingredient lookup index must exist.
5. A second import produces the same recipe documents without duplicates or
   unexpected changes. Snapshots omit MongoDB's internal `_id` and sort by recipe ID.
6. The API smoke test still passes after reimport.

The script `verify_sample_import.js` is run by `mongosh`, not Node.js, against
`integration_recipes`. If the bundled samples change, update its explicit
five-recipe expectation with the dataset change.

## Isolation and diagnostics

`docker-compose.integration.yml` is a standalone test configuration. It always
uses its own local MongoDB and fixed sample settings. It has no published host
ports and does not use private environment-file values. Read-only mounts expose
the sample files and check tools to the relevant containers. Each CI run gets
its own project name and volume.

Status, container logs and before/after snapshots are uploaded as a GitHub Actions
artifact, retained for seven days. Logs are collected even when a check fails.
Cleanup runs on success and failure and removes only that run's containers and
sample volume. The job has a 20-minute limit, and service startup has a bounded wait.

This checks the backend and its sample import. Browser behavior and the web app
are outside this workflow's current scope. Subsystem unit coverage remains in
the importer/recommender workflows; a GitHub-hosted run is required to confirm
the workflow itself passes in Actions.

## Run the same container checks locally

From the repository root, with Docker running, use a dedicated project name.
Do not combine this file with the local or production Compose files.

```sh
docker compose -p byteme-integration -f docker-compose.integration.yml up --build --wait --wait-timeout 180
docker compose -p byteme-integration -f docker-compose.integration.yml exec -T recommender python /tools/smoke_test.py
docker compose -p byteme-integration -f docker-compose.integration.yml exec -T mongo mongosh --quiet integration_recipes /checks/verify_sample_import.js > import-before.json
docker compose -p byteme-integration -f docker-compose.integration.yml run --rm --no-deps importer
docker compose -p byteme-integration -f docker-compose.integration.yml exec -T mongo mongosh --quiet integration_recipes /checks/verify_sample_import.js > import-after.json
diff -u import-before.json import-after.json
docker compose -p byteme-integration -f docker-compose.integration.yml exec -T recommender python /tools/smoke_test.py
```

Inspect a failure with the same `-p` and `-f` options followed by `ps --all` or
`logs --no-color`. Always clean up when finished, including after a failed check:

```sh
docker compose -p byteme-integration -f docker-compose.integration.yml down --volumes --remove-orphans
```

The cleanup deletes this integration project's disposable sample data. It does
not affect the normal Compose stack or Atlas. Keep the two optional snapshot
files outside Git, or delete them after inspection. The `diff` command shown is
available on macOS/Linux; on Windows, use your editor's file comparison.
