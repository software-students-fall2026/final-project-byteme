# Production routing and HTTPS

The live site uses HTTPS at [byteme-recipes.duckdns.org](https://byteme-recipes.duckdns.org/)
and the API at [byteme-api.duckdns.org](https://byteme-api.duckdns.org/ready).
Public website and API readiness checks passed with normal certificate validation
on 2026-12-16; automatic deployment also checks both public services.

HTTPS is enabled with `--https` on the two-service image deployment. Caddy
terminates TLS and routes the web and API hostnames to their containers:

| Public URL | Internal upstream |
|---|---|
| `https://APP_DOMAIN/` and web page routes | `web-app:5000` |
| `https://API_DOMAIN/` and API routes | `recommender:8000` |
| `https://API_DOMAIN/docs` | API interactive documentation |
| `https://API_DOMAIN/openapi.json` | API schema |

Separate hostnames preserve API paths without URL-prefix rewriting. The web app
continues to call the API server-side over the private Compose network. No browser
CORS configuration is needed for that flow. The original application host ports
remain bound to localhost; only the proxy publishes public TCP ports 80 and 443.

## Prerequisites on the deployment server

1. A Docker host with the [image deployment prerequisites](README.md), two
   published application images, Atlas network access, and imported recipes.
2. Two hostnames you control, such as `recipes.your-domain.org` and
   `api.recipes.your-domain.org`. Point their DNS A records at the server's public
   IPv4 address. If AAAA records exist, IPv6 must also reach this server.
3. Inbound TCP 80 and 443 allowed by the server and cloud firewall, with no other
   service occupying those ports. Keep backend ports 5000/8000 out of public
   firewall rules. Preserve the SSH access you use to administer the server.
4. Outbound Internet access for certificate issuance/renewal and registry pulls.
   Caddy handles HTTP-to-HTTPS redirection and automatic certificate management.
   See the [official automatic HTTPS requirements](https://caddyserver.com/docs/automatic-https).

No domain registration, DNS changes, firewall changes, or public certificate
requests are performed by the configuration tests or the implementation itself.
An actual deployment with `--https` starts Caddy and may request public certificates.

## Configure and deploy

In your private `.env.deploy`, replace the example values with real settings:

```dotenv
APP_DOMAIN=recipes.your-domain.org
API_DOMAIN=api.recipes.your-domain.org
ACME_EMAIL=you@your-domain.org
```

Use plain hostnames without a scheme, port, path, or wildcard. The deployment
command rejects identical hostnames, IP addresses, local/test domains, copied
`example.com` values, and malformed contact emails. Validation checks syntax;
it does not prove domain ownership, DNS correctness, or reachability.

Validate without pulling images, starting containers, or requesting certificates:

```sh
python3 tools/deploy.py --image your-account/byteme-recommender:API_COMMIT_SHA --web-image your-account/byteme-web-app:WEB_COMMIT_SHA --https --dry-run
```

When the server, DNS, and firewall are ready, use the same command without
`--dry-run`. `--https` adds `docker-compose.https.yml` to the base image deployment,
pulls Caddy as well as the two application images, and starts the proxy after both
applications are healthy. Keep using `--https` on subsequent HTTPS deployments.
The normal command without this option keeps its existing localhost-only mode.

The proxy image is the official `caddy:2.11.9-alpine` release. Its configuration is
read-only and its admin API is available only inside the container on loopback.
The backend application servers trust forwarded scheme metadata from their
private network; Caddy supplies that metadata. Do not expose the backend ports
publicly or attach untrusted containers to this deployment network. The web route
removes alternate client-supplied scheme headers before forwarding to Gunicorn.

## Verify actual HTTPS after deployment

The proxy health check only confirms that its admin/config endpoint is running.
A healthy container is **not proof of successful public certificate issuance**.
The deployment command says to verify public HTTPS separately rather than
claiming the certificate is ready.

After DNS resolves to the server, verify these with normal certificate validation:

```sh
curl --fail --head http://byteme-recipes.duckdns.org/
curl --fail https://byteme-recipes.duckdns.org/health
curl --fail https://byteme-api.duckdns.org/ready
python3 tools/smoke_test.py --base-url https://byteme-api.duckdns.org
```

The HTTP request should redirect to HTTPS. Then open the web app and verify the
ingredient input, results, recipe details, and shopping list. Do not disable TLS
verification to hide a certificate problem. These public checks exercise the
actual server and certificates; the isolated TLS tests below exercise a private
test CA and are a separate verification layer.

## Persistence, inspection and recovery

Named `caddy-data` and `caddy-config` volumes retain certificate/account state
across container recreation. Keep the deployment project name stable and preserve
these volumes during releases. Normal `down` keeps them; `down --volumes` deletes
them and may cause fresh certificate requests on restart. Protect and back up
the certificate volume as private server state; never commit it.

For direct Compose commands, set both selected image variables in the shell or
private env file, then use the same project and both files:

```sh
docker compose --env-file .env.deploy -p byteme-production -f docker-compose.deploy.yml -f docker-compose.https.yml ps --all
docker compose --env-file .env.deploy -p byteme-production -f docker-compose.deploy.yml -f docker-compose.https.yml logs reverse-proxy
```

The automatic deployment script recreates the proxy after the apps are healthy
so Git replacements of bind-mounted files are picked up. For manual recovery
when proxy files were replaced by Git, use the same Compose options followed by
`up -d --no-deps --force-recreate --wait reverse-proxy`. If files were edited in
place, a Caddy reload can apply them without a recreate. Bind-mount changes alone
do not trigger a Compose recreate, and restarting a container does not guarantee
that a replaced file's new inode is mounted. Preserve the certificate volumes.

Certificate errors usually require checking DNS, IPv6 records, firewall access,
port conflicts, or CA rate limits. Review logs locally before sharing them.
Changing to the command without `--https` does not remove an existing proxy;
remove/stop that service explicitly when intentionally disabling public HTTPS.
Application rollback still uses an explicit pair of earlier image releases.

## Configuration and TLS tests

```sh
python3 -m unittest discover -s tools/tests -p test_deploy.py -v
python3 integration/test_https.py -v
```

The first command uses mocked Docker calls. The second needs Docker and downloads
the official Caddy and Python images. It adapts the real production configuration
offline, checks Compose wiring and storage, then uses the same routes with a
temporary **private test CA** and two small echo backends. Its Docker network has
no external access; no host ports are published. It verifies
certificate-checked TLS, HTTP redirects, host/path routing, POST bodies, forwarded
scheme handling, and the proxy health command. The test does not change the OS
trust store or request public certificates. Test containers, network and temporary
certificate files are removed afterward.

Both test groups run in the Deployment Tools workflow. These checks validate the
proxy layer; the backend integration workflow and real user-flow checks remain
separate. DigitalOcean was provisioned manually; the
[automatic deployment workflow](AUTOMATIC.md) now runs these checks before
updating the server and verifying public HTTPS.
