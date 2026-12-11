# API smoke test

Check a running local or deployed recommender through its HTTP API. The tool uses
only Python's standard library (Python 3.12 or newer); it needs no MongoDB URI,
database password, or extra packages. All requests read application data. The two
POST endpoints calculate recommendations and a shopping list without saving them.

## Run

From the repository root, after starting the API and importing recipes:

```sh
python3 tools/smoke_test.py
```

For the bundled sample data, the default ingredients are eggs, tomatoes, and
olive oil. For another dataset or deployment, customize the URL and ingredients:

```sh
python3 tools/smoke_test.py --base-url https://example.com/api --timeout 10 --ingredients eggs tomatoes "olive oil"
```

`--base-url` defaults to `http://localhost:8000`. An optional route prefix is
preserved. Supply the HTTP API URL, never an Atlas connection string. URLs with
credentials, query parameters, or fragments are rejected. Quote ingredient names
that contain spaces. `--timeout` is a finite positive number of seconds **per
request**, not a total duration. There are no automatic retries.

The five checks run in order and stop at the first failure:

1. `/health` reports the running process.
2. `/ready` reports database connectivity.
3. `/recommendations` returns a usable recipe for the supplied ingredients.
4. `/recipes/{recipe_id}` returns that recipe's identity, steps and ingredients.
5. `/shopping-list` returns exactly the recommended recipe's missing ingredients,
   with no duplicates and the correct recipe reference.

The recipe ID comes from the recommendation, so the tool does not depend on
sample IDs. Pantry assumptions are disabled for both requests to keep their
ingredient comparison consistent. An empty shopping list passes when no
ingredients are missing; an empty recommendation list fails with an import/input
hint. Success verifies this one recipe flow, not the entire dataset or web app.

Exit codes: **0** for success, **1** for HTTP, connection, timeout, JSON, or response
validation failures, **2** for invalid command-line arguments. Passed checks go
to stdout and failures to stderr. Failure messages omit response bodies and
low-level connection details. Keep TLS verification enabled for HTTPS URLs.

## Tests

From the repository root:

```sh
python3 -m unittest discover -s tools/tests -v
```

The tests cover request bodies and paths, CLI validation and exit codes,
timeouts, unavailable services, malformed responses, empty data, recipe-detail
mismatches, and inconsistent shopping lists. One test runs a temporary HTTP server
on loopback; no external service or Atlas credentials are used.
