# Automatic deployment to the existing server

The **Production Deployment** workflow runs on pushes to `main`/`master` and
can be started manually from Actions. Only `main` can update production. It
calls the existing recommender, web app, integration and deployment-tool workflows
for the same commit. Image publishing and all four workflows must succeed before
SSH is attempted. Pull requests run their existing checks and do not deploy.

The reusable image workflows publish on pushes and manual production runs. Their
former push triggers are owned by Production Deployment to avoid duplicate image
builds. Importer publishing remains independent; deployment does not import data.

## One-time setup

The server must already have Git, Python 3, Docker/Compose, Bash and `flock`
(Ubuntu's util-linux), with the repository at `/opt/final-project-byteme` and a
working private `.env.deploy` there. Keep Atlas credentials and the existing
persistent `SECRET_KEY` on the server. Set its real HTTPS names and contact email
as described in [HTTPS.md](HTTPS.md). Both application images must be public, or
the server must already have Docker Hub read access through `docker login`.

1. On your Mac, create a **separate automation SSH key**, preserving your personal
   key. Use no passphrase for this dedicated key so Actions can connect unattended:

   ```sh
   ssh-keygen -t ed25519 -f ~/.ssh/byteme_actions -C byteme-github-actions
   ```

   At the passphrase prompts press Enter. If that filename already exists, use
   a new filename instead of overwriting it. The private key stays private.

2. Add only `~/.ssh/byteme_actions.pub` to the deployment account's
   `~/.ssh/authorized_keys` on the server. Prefix the entry with `restrict ` to
   disable interactive terminals, forwarding and agent access for this key.
   The account needs write access to the checkout, read access to `.env.deploy`,
   and Docker access. The current manually provisioned server uses `root`;
   a dedicated account with Docker access also works but still has substantial
   server privileges. Do not use this key for unrelated systems.
3. Use the server's **verified** SSH host-key entry, such as the existing line
   in your Mac's `~/.ssh/known_hosts`. Compare its SHA256 fingerprint in the
   DigitalOcean console before trusting it. Do not disable host checking or
   trust an unverified `ssh-keyscan` from the workflow.
4. In repository Settings → Environments create **production**. Configure it
   to permit deployments from `main` only. Leave required-reviewer rules off
   if every successful main update should deploy without manual approval.
5. Add these **production environment secrets**:

   | Secret | Value |
   |---|---|
   | `DEPLOY_HOST` | Server IP or hostname, e.g. `159.223.187.239` |
   | `DEPLOY_USER` | Deployment account, currently `root` |
   | `DEPLOY_SSH_KEY` | Entire dedicated automation private key, including BEGIN/END lines |
   | `DEPLOY_KNOWN_HOSTS` | Verified known_hosts line for DEPLOY_HOST on SSH port 22 |

   Keep `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` as **repository secrets**:
   the image build jobs need them before the production environment job starts.
   Never put the private key, database URI or session secret in a commit, chat,
   screenshot or issue.
6. Add these **production environment variables**, matching `.env.deploy`:

   ```text
   APP_DOMAIN=byteme-recipes.duckdns.org
   API_DOMAIN=byteme-api.duckdns.org
   ```

7. Commit/push this change in its own PR. After review and merge, watch
   Actions → Production Deployment. You can retry a failed run or select
   Run workflow with branch **main**. No remote deployment happens until this
   workflow is merged and the above credentials are configured.

## Behavior and recovery

Deployments are serialized in Actions without cancelling an active deployment.
A server lock also serializes automated SSH deployments. The server fetches
`main` and skips a release if it has already been superseded. It refuses to
replace modified tracked files. It checks out the tested commit in detached-HEAD
mode; the ignored `.env.deploy` remains untouched. To update this server
manually later, use an explicit fetch/checkout, rather than plain `git pull`.

Both images use the full tested commit SHA, never `latest`. The existing
`tools/deploy.py` validates settings, pulls both images before updating services,
and waits for health checks. The proxy is recreated afterward so Git replacements
of bind-mounted configuration are picked up. Its certificate volumes are retained.
A short interruption is possible; this is not a zero-downtime rollout. Tags can
be overwritten in Docker Hub, so restrict registry publishing access.

After SSH finishes, the runner verifies the public website and runs all five API
smoke checks over trusted HTTPS. This does not test browser login or shopping-list
sessions; check those manually after authentication changes. A skipped superseded
run checks the currently live site, rather than proving that skipped commit ran.

A startup or public-check failure makes Actions fail and may leave an updated
service running. There is no automatic rollback. Inspect the server privately,
then run `tools/deploy.py --https` with the previous known-good image pair and
matching deployment configuration as described in [README.md](README.md).
Never print `.env.deploy`, rendered Compose configuration or private keys in CI.

Local checks (no SSH, registry writes or production credentials):

```sh
bash -n deployment/deploy_remote.sh
python3 -m unittest discover -s deployment/tests -v
```

The tests exercise invalid input, missing settings, dirty server files, stale
releases, failed fetch/checkout/deployment, proxy failure redaction and successful
command ordering. Git/Docker/Python/locking are mocked; a live Actions run is
still required to verify environment access and server permissions.
