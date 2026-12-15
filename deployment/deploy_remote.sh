#!/usr/bin/env bash
# Executed through SSH only after image builds, integration and tool checks pass.
set -euo pipefail

release=${1:-}
namespace=${2:-}
if [[ ! "$release" =~ ^[a-f0-9]{40}$ || ! "$namespace" =~ ^[a-z0-9][a-z0-9_-]*$ ]]; then
  echo 'Expected a full commit SHA and Docker Hub namespace.' >&2
  exit 2
fi

cd "${BYTEME_DEPLOY_DIR:-/opt/final-project-byteme}"
# Serializes server updates even if another workflow or SSH connection is used.
exec 9>.git/byteme-deploy.lock
flock -w 600 9
if [[ ! -f .env.deploy ]]; then
  echo 'Missing server .env.deploy; configure the server first.' >&2
  exit 1
fi
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo 'Tracked server files have local edits; refusing to overwrite them.' >&2
  exit 1
fi

git fetch --quiet origin main
if [[ "$(git rev-parse FETCH_HEAD)" != "$release" ]]; then
  echo 'Skipping superseded release: main has moved to another commit.'
  exit 0
fi
git checkout --quiet --detach "$release"
api_image="$namespace/byteme-recommender:$release"
web_image="$namespace/byteme-web-app:$release"
python3 tools/deploy.py --env-file .env.deploy \
  --image "$api_image" --web-image "$web_image" --https --wait-timeout 180

# A bind-mounted Caddy file replaced by Git may otherwise retain its old inode.
# Recreate only the proxy after the applications are healthy; retain TLS volumes.
proxy_output=$(mktemp)
trap 'rm -f "$proxy_output"' EXIT
if ! RECOMMENDER_IMAGE="$api_image" WEB_APP_IMAGE="$web_image" \
  docker compose --env-file .env.deploy --project-name byteme-production \
  --file docker-compose.deploy.yml --file docker-compose.https.yml \
  up --detach --no-deps --no-build --pull never --force-recreate \
  --wait --wait-timeout 90 reverse-proxy > "$proxy_output" 2>&1; then
  echo 'Proxy refresh failed; inspect Docker on the server. Output hidden to protect credentials.' >&2
  exit 1
fi
printf 'Production updated to %s.\n' "$release"
