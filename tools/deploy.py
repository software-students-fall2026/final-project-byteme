"""Deploy selected web app and recommender images on the current Docker host."""

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


class DeploymentError(Exception):
    """Configuration or Docker operations prevented a healthy deployment."""


def release_image(value):
    """Require an explicit version tag or SHA-256 digest, excluding latest."""
    if "@sha256:" in value:
        name, digest = value.rsplit("@sha256:", 1)
        valid_version = re.fullmatch(r"[a-fA-F0-9]{64}", digest)
    elif ":" in value.rsplit("/", 1)[-1]:
        name, tag = value.rsplit(":", 1)
        valid_version = re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", tag)
        valid_version = valid_version and tag.lower() != "latest"
    else:
        name, valid_version = "", False
    valid_name = re.fullmatch(r"[a-z0-9][a-z0-9._:/-]*[a-z0-9]", name)
    if not valid_name or not valid_version or "://" in name:
        raise argparse.ArgumentTypeError(
            "Use a repository with an explicit version tag or sha256 digest; latest is not allowed"
        )
    return value


def wait_seconds(value):
    """Bound the readiness wait to between one second and one hour."""
    try:
        seconds = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Wait timeout must be an integer") from error
    if not 1 <= seconds <= 3600:
        raise argparse.ArgumentTypeError(
            "Wait timeout must be between 1 and 3600 seconds"
        )
    return seconds


def project_name(value):
    """Keep deployment resources in one explicitly named Compose project."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value):
        raise argparse.ArgumentTypeError(
            "Use lowercase letters, numbers, underscores or hyphens"
        )
    return value


def compose_command(command, environment, timeout, stage):
    """Capture Docker output so failures do not print interpolated credentials."""
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=True,
            timeout=timeout,
        )
    except FileNotFoundError as error:
        raise DeploymentError(
            "Docker was not found; install Docker and its Compose plugin"
        ) from error
    except subprocess.TimeoutExpired as error:
        raise DeploymentError(f"{stage} timed out") from error
    except subprocess.CalledProcessError as error:
        raise DeploymentError(
            f"{stage} failed; inspect Docker locally. "
            "Command output is hidden to protect credentials."
        ) from error
    except OSError as error:
        raise DeploymentError(f"{stage} could not run") from error
    return result.stdout


def validate_configuration(raw, image, web_image):
    """Validate both release images, internal API routing and database settings."""
    try:
        services = json.loads(raw)["services"]
        service = services["recommender"]
        uri = service["environment"]["MONGO_URI"]
        parsed = urlsplit(uri)
        valid_uri = parsed.scheme in {"mongodb", "mongodb+srv"} and parsed.hostname
        placeholders = ("DATABASE_USER", "URL_ENCODED_PASSWORD", "CLUSTER.mongodb.net")
        if (
            service["image"] != image
            or not valid_uri
            or any(item in uri for item in placeholders)
        ):
            raise ValueError("Unconfigured deployment")
        web = services["web-app"]
        secret = web["environment"]["SECRET_KEY"]
        if (
            web["image"] != web_image
            or web["environment"]["RECOMMENDER_URL"] != "http://recommender:8000"
            or len(secret) < 32
            or secret.startswith("replace-with")
        ):
            raise ValueError("Unconfigured web app")
    except (KeyError, TypeError, ValueError) as error:
        raise DeploymentError(
            "Invalid deployment settings; check both images, internal API URL "
            "database placeholders and SECRET_KEY"
        ) from error
    return services


def public_hostname(value):
    """Accept explicit DNS hostnames, excluding IPs, examples and local-only names."""
    if not isinstance(value, str) or len(value) > 253:
        return False
    hostname = value.lower()
    labels = hostname.split(".")
    if len(labels) < 2 or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels
    ):
        return False
    if labels[-1] in {"test", "invalid", "example", "localhost", "local", "internal"}:
        return False
    if any(
        hostname == example or hostname.endswith("." + example)
        for example in ("example.com", "example.org", "example.net")
    ):
        return False
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        return True
    return False


def validate_https(services):
    """Require separate real hostnames and a usable ACME contact before deployment."""
    try:
        settings = services["reverse-proxy"]["environment"]
        app_domain, api_domain = settings["APP_DOMAIN"], settings["API_DOMAIN"]
        email = settings["ACME_EMAIL"]
        if (
            not public_hostname(app_domain)
            or not public_hostname(api_domain)
            or app_domain.lower() == api_domain.lower()
        ):
            raise ValueError("Invalid hostname")
        if not isinstance(email, str) or not re.fullmatch(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}", email
        ):
            raise ValueError("Invalid email")
        if not public_hostname(email.rsplit("@", 1)[1]):
            raise ValueError("Example email")
    except (KeyError, TypeError, ValueError) as error:
        raise DeploymentError(
            "Invalid HTTPS settings; set distinct APP_DOMAIN/API_DOMAIN hostnames "
            "and a real ACME_EMAIL instead of examples"
        ) from error


def deploy(args):
    """Pull both releases before updating services and wait for both health checks."""
    env_file = Path(args.env_file).expanduser().resolve()
    if not env_file.is_file():
        raise DeploymentError(
            "Environment file is missing; create it from env.deploy.example"
        )
    compose_file = ROOT / "docker-compose.deploy.yml"
    if not compose_file.is_file():
        raise DeploymentError(
            "docker-compose.deploy.yml is missing from the repository root"
        )
    environment = dict(
        os.environ, RECOMMENDER_IMAGE=args.image, WEB_APP_IMAGE=args.web_image
    )
    command = [
        "docker",
        "compose",
        "--env-file",
        str(env_file),
        "--project-name",
        args.project,
        "--file",
        str(compose_file),
    ]
    services = ["recommender", "web-app"]
    if args.https:
        required = [
            ROOT / "docker-compose.https.yml",
            ROOT / "deployment/proxy/Caddyfile",
            ROOT / "deployment/proxy/routes.caddy",
        ]
        if not all(path.is_file() for path in required):
            raise DeploymentError(
                "HTTPS Compose file or proxy configuration is missing"
            )
        command += ["--file", str(required[0])]
        services.append("reverse-proxy")
    raw = compose_command(
        command + ["config", "--format", "json"],
        environment,
        30,
        "Configuration validation",
    )
    settings = validate_configuration(raw, args.image, args.web_image)
    if args.https:
        validate_https(settings)
    print("Deployment configuration is valid.")
    if args.dry_run:
        print("Dry run: no images pulled and no containers changed.")
        return
    if not args.skip_pull:
        print("Pulling both selected release images...")
        compose_command(command + ["pull"] + services, environment, 300, "Image pull")
    print(
        "Starting recommender and web app; waiting for both services to be healthy..."
    )
    compose_command(
        command
        + [
            "up",
            "--detach",
            "--no-build",
            "--pull",
            "never",
            "--wait",
            "--wait-timeout",
            str(args.wait_timeout),
        ]
        + services,
        environment,
        args.wait_timeout + 30,
        "Service startup/readiness",
    )
    print("Deployment succeeded: recommender and web app are healthy.")
    if args.https:
        print(
            "Reverse proxy is running; verify public HTTPS and certificate issuance separately."
        )


def main(argv=None):
    """Exit 0 for a healthy deployment/valid dry run, 1 on failure, or 2 for CLI errors."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=release_image)
    parser.add_argument(
        "--web-image", required=True, type=release_image, help="Versioned web app image"
    )
    parser.add_argument("--env-file", default=str(ROOT / ".env.deploy"))
    parser.add_argument("--project", type=project_name, default="byteme-production")
    parser.add_argument("--wait-timeout", type=wait_seconds, default=120)
    parser.add_argument(
        "--https", action="store_true", help="Enable the public HTTPS reverse proxy"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate settings without changing containers",
    )
    parser.add_argument(
        "--skip-pull",
        action="store_true",
        help="Use an already cached image for offline recovery or local testing",
    )
    args = parser.parse_args(argv)
    try:
        deploy(args)
    except DeploymentError as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
