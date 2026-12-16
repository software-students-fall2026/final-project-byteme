# Deploy web app and recommender releases

`tools/deploy.py` runs selected, published web app and recommender images on the
current Docker host. The live DigitalOcean deployment uses it through the
[automatic SSH workflow](AUTOMATIC.md); it can also run on a local test host.
The command itself does not provision cloud resources, connect over SSH or
import recipes. Public HTTPS is configured through [HTTPS.md](HTTPS.md).
Its unit tests need no cloud credentials.

## Live deployment

- Website: [byteme-recipes.duckdns.org](https://byteme-recipes.duckdns.org/)
- API docs: [byteme-api.duckdns.org/docs](https://byteme-api.duckdns.org/docs)
- Host: Ubuntu DigitalOcean Droplet; checkout `/opt/final-project-byteme`.
- Services: Flask web app, FastAPI recommender and Caddy; data stays in MongoDB Atlas.
- Private configuration: `/opt/final-project-byteme/.env.deploy`.
- Verification: the [production run for `b0bf7a1`](https://github.com/software-students-fall2026/final-project-byteme/actions/runs/49670879032)
  was verified successful on 2026-12-16; read-only public website/readiness
  checks also returned 200.

Normal updates go through a reviewed PR to `main`, followed by automatic build,
test and deployment. The commands below are for setup, inspection or recovery;
coordinate manual server updates so they do not overlap an active workflow.

## Configuration files

| Compose file | Purpose |
|---|---|
| `docker-compose.yml` | Build and run the local development stack |
| `docker-compose.production.yml` | Build importer/API locally against Atlas |
| `docker-compose.deploy.yml` | Run selected published API and web images without building |
| `docker-compose.https.yml` | Optional HTTPS layer added to the image deployment |

Use the image-only file on the deployment host. It runs the API and web app, creates no
MongoDB container, and binds both services to `127.0.0.1`. The API is at port 8000 and
the web app at port 5000 by default. Use the optional [HTTPS layer](HTTPS.md) for public access.
Combine only the files documented for that mode.

The web app starts after API readiness succeeds and connects over the internal Compose
network at `http://recommender:8000`. Both the recommender and web app receive database credentials; the web app stores
user accounts in MongoDB and requires a persistent `SECRET_KEY`.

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

Environment variables: `MONGO_URI` is required; `MONGO_DB` defaults to `recipes_app`;
`API_PORT` defaults to `8000`; `WEB_PORT` defaults to `5000`. The command sets
`RECOMMENDER_IMAGE` from the required `--image` argument and `WEB_APP_IMAGE` from the
required `--web-image` argument. As with other Compose commands, exported shell
variables override values in the environment file. `SECRET_KEY` is required and signs web app login sessions; use a random value of at least 32 characters. The web app also uses `MONGO_URI` and `MONGO_DB` to store users.

## Select and validate a release

The recommender and web app image workflows assign both `latest` and the full Git commit
SHA as tags on a successful push build. Verify both selected images exist on Docker Hub
before deployment. The images can use different tags or digests; each must identify the
intended service release.

Use an explicit release tag or digest. Replace the example below with your actual Docker
Hub account and commit SHA:

```sh
python3 tools/deploy.py --image your-account/byteme-recommender:API_COMMIT_SHA --web-image your-account/byteme-web-app:WEB_COMMIT_SHA --dry-run
```

A digest such as `your-account/byteme-recommender@sha256:...` is also accepted when all
64 digest characters are supplied. Unversioned images and `latest` are rejected. Tags
identify releases but can be overwritten in a registry; digests pin exact image
contents.

`--dry-run` resolves and validates Compose settings without pulling images or changing
containers. It does not test registry access, Atlas connectivity, available ports, or
actual service health. Placeholder database settings fail validation. Rendered
configuration and Docker subprocess output are captured instead of printed to avoid
exposing credentials.

## Deploy

```sh
python3 tools/deploy.py --image your-account/byteme-recommender:API_COMMIT_SHA --web-image your-account/byteme-web-app:WEB_COMMIT_SHA
```

The command validates both image selections and settings, then pulls both images before
starting either service. It starts the API, waits for its `/ready` health check, starts
the web app, and waits for `/health`. Neither image is built or pulled again during
startup. Success is printed only after Compose reports both containers healthy. API
readiness checks database connectivity; it does not prove recipes exist. The web health
endpoint checks its running process; verify an actual recommendation through the web
interface after deployment.

Existing command users must now add `--web-image`. Existing private environment files
can keep their API/database settings; `WEB_PORT` defaults to 5000 when absent. The
command does not edit those files.

Use `--env-file /path/to/private.env`, `--project byteme-production`, or `--wait-timeout
180` to override the defaults. Keep the project name stable across releases so Compose
replaces the same service. The default readiness wait is 120 seconds, bounded to 1–3600.
Configuration validation has a 30-second process timeout; pulling has a 300-second
timeout. Docker must have permission to access the environment file and the daemon. The
command uses the current Docker context.

`--skip-pull` uses already cached API and web images for local testing or offline
recovery. It does not build or download images, and fails if either is unavailable.
Normal releases should use the default pull behavior.

Exit codes: **0** for a healthy deployment or validated dry run, **1** for
configuration/pull/startup failures, **2** for invalid arguments. A pull failure for
either image does not run the startup command. A startup failure may leave one or both
new containers unhealthy; the tool does not automatically roll back or provide zero
downtime. An outer process timeout stops waiting for the Docker CLI; inspect container
state before retrying because Docker operations may still have taken effect.

## Inspect or recover

For direct Compose commands, set both `RECOMMENDER_IMAGE` and `WEB_APP_IMAGE` to the
same selected releases in your local shell or private environment file first;
`deploy.py` sets them only for its own subprocesses. Then inspect the deployment on its
host using the same environment file and project:

```sh
docker compose --env-file .env.deploy -p byteme-production -f docker-compose.deploy.yml ps --all
```

Inspect logs locally if necessary and redact secrets before sharing them. The tool
intentionally does not print captured Docker errors.

To return to a known working release pair, rerun `deploy.py` with the earlier API and
web versions and the same project/configuration. This is an explicit operator action,
not automatic rollback. Validate the API with the smoke-test tool and check the web
ingredient input, recommendation results, recipe details and shopping list pages.

## Tests and delivery checks

```sh
python3 -m unittest discover -s tools/tests -p test_deploy.py -v
```

The tests mock Docker operations and use dummy environment files. They verify both
release selections, internal API routing, command ordering, health waits, dry runs,
offline mode, missing settings, failed pulls/startups, timeouts, exit codes and secret
redaction. The Deployment Tools workflow checks formatting, lint and at least 80%
coverage.

The server, Atlas access, published app images, public HTTPS and automatic
remote deployment have been verified. Remaining delivery work is tracked in
[HANDOFF.md](../HANDOFF.md): saved-list integration coverage and final browser
checks, dataset scope, private course-admin configuration delivery, and hosting
ownership/shutdown arrangements.

## Optional production HTTPS

Use `--https` to add the Caddy proxy, with distinct `APP_DOMAIN`/`API_DOMAIN`
values and `ACME_EMAIL` in the private environment file. Both application images
remain required. See [HTTPS.md](HTTPS.md) for DNS/firewall requirements, certificate
persistence, dry runs, local TLS tests and public verification. The proxy health
check does not certify that public certificates have been issued.

## Automatic deployment

See [AUTOMATIC.md](AUTOMATIC.md) for the Production Deployment workflow, dedicated
SSH key, GitHub environment settings, release checks and recovery steps.
