# Deploy a recommender release

`tools/deploy.py` runs a selected, published recommender image on the current
Docker host. It is intended to be run on the eventual DigitalOcean server, or
on a local Docker host for testing. It does not provision cloud resources,
connect over SSH, deploy the web app, import recipes, or configure public HTTPS.
No GitHub Secrets or DigitalOcean account are needed for its unit tests.

## Configuration files

| Compose file | Purpose |
|---|---|
| `docker-compose.yml` | Build and run the local development stack |
| `docker-compose.production.yml` | Build importer/API locally against Atlas |
| `docker-compose.deploy.yml` | Run a selected published API image without building |

Use the image-only file on the deployment host. It runs only the recommender,
creates no MongoDB container, and binds the API to `127.0.0.1` by default.
A future reverse proxy can provide HTTPS. Do not merge the Compose files.

1. Install Python 3.12+, Docker and a current Docker Compose v2 plugin with
   `up --wait` support. Run from a checkout containing the deployment files.
2. Copy `env.deploy.example` to `.env.deploy` at the repository root.
3. Replace the database placeholders with your Atlas database user's connection
   string. URL-encode special characters in credentials; preserve the enclosing
   single quotes so Compose does not expand dollar signs. The real file is
   ignored by Git. Never paste resolved configuration into a PR.
4. Allow the deployment server's IP in Atlas and import recipes separately.
   Use database-specific credentials that permit the API's startup index creation.
5. If the image repository is private, authenticate with `docker login` locally.
   The deployment command never accepts registry credentials on its command line.

Environment variables: `MONGO_URI` is required; `MONGO_DB` defaults to
`recipes_app`; `API_PORT` defaults to `8000`. The command sets
`RECOMMENDER_IMAGE` from the required `--image` argument. As with other Compose
commands, exported shell variables override values in the environment file.

## Select and validate a release

The recommender image workflow now assigns both `latest` and the full Git commit
SHA as tags on a successful push build. Earlier images may have only `latest`;
the new SHA tag will exist only after this workflow change is merged and its
push build succeeds. Verify the image exists on Docker Hub before deployment.

Use an explicit release tag or digest. Replace the example below with your actual
Docker Hub account and commit SHA:

```sh
python3 tools/deploy.py --image your-account/byteme-recommender:YOUR_COMMIT_SHA --dry-run
```

A digest such as `your-account/byteme-recommender@sha256:...` is also accepted
when all 64 digest characters are supplied. Unversioned images and `latest` are
rejected. Tags identify releases but can be overwritten in a registry; digests
pin exact image contents.

`--dry-run` resolves and validates Compose settings without pulling images or
changing containers. It does not test registry access, Atlas connectivity,
available ports, or actual service health. Placeholder database settings fail
validation. Rendered configuration and Docker subprocess output are captured
instead of printed to avoid exposing credentials.

## Deploy

```sh
python3 tools/deploy.py --image your-account/byteme-recommender:YOUR_COMMIT_SHA
```

The command validates settings, pulls the selected image, starts only the API
without building or pulling again, and waits for the container's `/ready` health
check. Success is printed only after Compose reports it healthy. Readiness checks
database connectivity; it does not guarantee that recipes exist.

Use `--env-file /path/to/private.env`, `--project byteme-production`, or
`--wait-timeout 180` to override the defaults. Keep the project name stable across
releases so Compose replaces the same service. The default readiness wait is 120
seconds, bounded to 1–3600. Configuration validation has a 30-second process
timeout; pulling has a 300-second timeout. Docker must have permission to access
the environment file and the daemon. The command uses the current Docker context.

`--skip-pull` uses an already cached image for local testing or offline recovery.
It does not build or download an image, and fails if the image is unavailable.
Normal releases should use the default pull behavior.

Exit codes: **0** for a healthy deployment or validated dry run, **1** for
configuration/pull/startup failures, **2** for invalid arguments. A pull failure
does not run the startup command. A startup failure may leave the new container
unhealthy; the tool does not automatically roll back or provide zero downtime.
An outer process timeout stops waiting for the Docker CLI; inspect container
state before retrying because Docker operations may still have taken effect.

## Inspect or recover

For direct Compose commands, set `RECOMMENDER_IMAGE` to the same release in your
local shell or private environment file first; `deploy.py` sets it only for its
own subprocesses. Then inspect the deployment on its host using the same
environment file and project:

```sh
docker compose --env-file .env.deploy -p byteme-production -f docker-compose.deploy.yml ps --all
```

Inspect logs locally if necessary and redact secrets before
sharing them. The tool intentionally does not print captured Docker errors.

To return to a known working image, rerun `deploy.py --image` with that earlier
version and the same project/configuration. This is an explicit operator action,
not automatic rollback. Validate the API with the smoke-test tool after its PR
has merged, or through `/docs`, including recommendations and a shopping list.

## Tests and remaining work

```sh
python3 -m unittest discover -s tools/tests -p test_deploy.py -v
```

The tests mock Docker operations and use dummy environment files. They verify
release selection, command ordering, readiness waits, dry runs, offline mode,
missing settings, failed pulls/startups, timeouts, exit codes and secret redaction.
The Deployment Tools workflow checks formatting, lint and at least 80% coverage.

Still required for online delivery: agree on hosting cost, provision the server,
configure Atlas access and HTTPS, publish the release image, run the command on
that host, wire it into automatic deployment, add the web app, and verify the
full user flow. This PR does not carry out those external actions.
