"""Deployment orchestration tests never contact a real Docker host or database."""

import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from tools import deploy

IMAGE = "example/byteme-recommender:release-123"
WEB_IMAGE = "example/byteme-web-app:release-456"


def configuration(
    uri="mongodb://mongo:27017",
    image=IMAGE,
    web_image=WEB_IMAGE,
    api_url="http://recommender:8000",
    secret="s" * 32,
):
    """Resolved Compose data contains dummy credentials only."""
    return json.dumps(
        {
            "services": {
                "recommender": {
                    "image": image,
                    "environment": {"MONGO_URI": uri},
                },
                "web-app": {
                    "image": web_image,
                    "environment": {"RECOMMENDER_URL": api_url, "SECRET_KEY": secret},
                },
            }
        }
    )


class DeploymentTestCase(unittest.TestCase):
    """Shared CLI fixtures for deployment orchestration tests."""

    def setUp(self):
        """Use a private temporary example instead of any real environment file."""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env_file = Path(self.temp.name) / "deployment.env"
        self.env_file.write_text("MONGO_URI=mongodb://mongo:27017\n")

    def invoke(self, extra=None, side_effect=None):
        """Capture CLI output and substitute Docker's process results."""
        argv = [
            "--image",
            IMAGE,
            "--web-image",
            WEB_IMAGE,
            "--env-file",
            str(self.env_file),
        ] + (extra or [])
        out, err = io.StringIO(), io.StringIO()
        results = side_effect or [
            subprocess.CompletedProcess([], 0, configuration(), ""),
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "", ""),
        ]
        with patch.object(deploy.subprocess, "run", side_effect=results) as runner:
            with redirect_stdout(out), redirect_stderr(err):
                code = deploy.main(argv)
        return code, out.getvalue(), err.getvalue(), runner


class DeploymentTests(DeploymentTestCase):
    """Check ordering, failure isolation, argument safety and credential redaction."""

    def test_success_validates_then_pulls_then_waits(self):
        """A successful exit is possible only after the health-gated up command."""
        code, out, err, runner = self.invoke(
            extra=["--wait-timeout", "45", "--project", "test-deploy"]
        )
        self.assertEqual((code, err), (0, ""))
        self.assertIn("recommender and web app are healthy", out)
        calls = runner.call_args_list
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0].args[0][-3:], ["config", "--format", "json"])
        self.assertEqual(calls[1].args[0][-3:], ["pull", "recommender", "web-app"])
        self.assertEqual(
            calls[2].args[0][-10:],
            [
                "up",
                "--detach",
                "--no-build",
                "--pull",
                "never",
                "--wait",
                "--wait-timeout",
                "45",
                "recommender",
                "web-app",
            ],
        )
        self.assertEqual(calls[2].kwargs["timeout"], 75)
        for call in calls:
            self.assertIn(str(self.env_file.resolve()), call.args[0])
            self.assertIn("test-deploy", call.args[0])
            self.assertEqual(call.kwargs["env"]["RECOMMENDER_IMAGE"], IMAGE)
            self.assertEqual(call.kwargs["env"]["WEB_APP_IMAGE"], WEB_IMAGE)
            self.assertTrue(call.kwargs["capture_output"])
            self.assertTrue(call.kwargs["check"])
            self.assertNotIn("shell", call.kwargs)

    def test_dry_run_never_pulls_or_starts(self):
        """A dry run still checks resolved configuration but changes no containers."""
        code, out, _, runner = self.invoke(extra=["--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(runner.call_count, 1)
        self.assertIn("no containers changed", out)
        self.assertNotIn("Deployment succeeded", out)

    def test_skip_pull_uses_only_the_cached_image(self):
        """Offline mode never pulls, and up forbids pulling or building."""
        code, _, _, runner = self.invoke(extra=["--skip-pull"])
        self.assertEqual(code, 0)
        self.assertEqual(runner.call_count, 2)
        self.assertIn("--no-build", runner.call_args.args[0])
        self.assertIn("never", runner.call_args.args[0])

    def test_missing_environment_file_stops_before_docker(self):
        """A wrong path cannot start a deployment with implicit defaults."""
        self.env_file.unlink()
        code, _, err, runner = self.invoke()
        self.assertEqual(code, 1)
        self.assertIn("Environment file is missing", err)
        runner.assert_not_called()

    def test_missing_compose_file_stops_before_docker(self):
        """An incomplete checkout produces a direct failure."""
        with patch.object(deploy, "ROOT", Path(self.temp.name)):
            code, _, err, runner = self.invoke()
        self.assertEqual(code, 1)
        self.assertIn("docker-compose.deploy.yml is missing", err)
        runner.assert_not_called()

    def test_configuration_failure_never_pulls(self):
        """Do not modify a running release when Compose configuration is invalid."""
        failure = subprocess.CalledProcessError(
            1, [], stderr="SECRET database password"
        )
        code, out, err, runner = self.invoke(side_effect=[failure])
        self.assertEqual(code, 1)
        self.assertIn("Configuration validation failed", err)
        self.assertNotIn("SECRET", out + err)
        self.assertEqual(runner.call_count, 1)

    def test_pull_failure_never_replaces_running_container(self):
        """Authentication and missing-tag failures stop before up."""
        failure = subprocess.CalledProcessError(
            1, [], output="SECRET registry credentials"
        )
        code, out, err, runner = self.invoke(
            side_effect=[
                subprocess.CompletedProcess([], 0, configuration(), ""),
                failure,
            ]
        )
        self.assertEqual(code, 1)
        self.assertIn("Image pull failed", err)
        self.assertNotIn("SECRET", out + err)
        self.assertEqual(runner.call_count, 2)

    def test_unhealthy_service_is_not_reported_as_success(self):
        """Readiness failures produce a failing exit code after startup."""
        failure = subprocess.CalledProcessError(1, [], stderr="SECRET connection URI")
        code, out, err, _ = self.invoke(
            side_effect=[
                subprocess.CompletedProcess([], 0, configuration(), ""),
                subprocess.CompletedProcess([], 0, "", ""),
                failure,
            ]
        )
        self.assertEqual(code, 1)
        self.assertIn("Service startup/readiness failed", err)
        self.assertNotIn("Deployment succeeded", out)
        self.assertNotIn("SECRET", out + err)

    def test_process_errors_have_clear_private_messages(self):
        """Missing Docker, timeouts and OS errors do not expose subprocess output."""
        for error, message in [
            (FileNotFoundError("SECRET"), "Docker was not found"),
            (subprocess.TimeoutExpired([], 30, output="SECRET"), "timed out"),
            (PermissionError("SECRET"), "could not run"),
        ]:
            with self.subTest(error=type(error).__name__):
                code, out, err, _ = self.invoke(side_effect=[error])
                self.assertEqual(code, 1)
                self.assertIn(message, err)
                self.assertNotIn("SECRET", out + err)

    def test_unconfigured_database_is_rejected(self):
        """Copied examples and malformed JSON fail before pulling any image."""
        bad = ["not json", "[]", "{}", configuration(image="other/image:v1")]
        bad += [
            configuration(uri=value)
            for value in [
                "",
                "https://example.test",
                "mongodb://",
                "mongodb://[broken",
                "mongodb+srv://DATABASE_USER:URL_ENCODED_PASSWORD@CLUSTER.mongodb.net/",
            ]
        ]
        for raw in bad:
            with self.subTest(raw=raw):
                code, _, err, runner = self.invoke(
                    side_effect=[subprocess.CompletedProcess([], 0, raw, "")]
                )
                self.assertEqual(code, 1)
                self.assertIn("Invalid deployment settings", err)
                self.assertEqual(runner.call_count, 1)

    def test_invalid_web_configuration_stops_before_pulling(self):
        """A missing web service, wrong release or localhost API route cannot deploy."""
        missing = json.loads(configuration())
        del missing["services"]["web-app"]
        for raw in [
            json.dumps(missing),
            configuration(web_image="other/web:v1"),
            configuration(api_url="http://localhost:8000"),
        ]:
            with self.subTest(raw=raw):
                code, out, err, runner = self.invoke(
                    side_effect=[subprocess.CompletedProcess([], 0, raw, "")]
                )
                self.assertEqual(code, 1)
                self.assertIn("Invalid deployment settings", err)
                self.assertNotIn("Deployment succeeded", out)
                self.assertEqual(runner.call_count, 1)

    def test_weak_or_example_secret_key_is_rejected(self):
        """A missing, short or copied example key cannot deploy."""
        for secret in ["", "short", "replace-with-a-long-random-value"]:
            with self.subTest(secret=secret):
                raw = configuration(secret=secret)
                code, _, err, runner = self.invoke(
                    side_effect=[subprocess.CompletedProcess([], 0, raw, "")]
                )
                self.assertEqual(code, 1)
                self.assertIn("Invalid deployment settings", err)
                self.assertEqual(runner.call_count, 1)

    def test_web_image_accepts_an_independent_digest(self):
        """The two images need not use identical release tags or commit SHAs."""
        web_image = "example/web-app@sha256:" + "b" * 64
        code, _, _, runner = self.invoke(
            extra=["--web-image", web_image, "--dry-run"],
            side_effect=[
                subprocess.CompletedProcess(
                    [], 0, configuration(web_image=web_image), ""
                )
            ],
        )
        self.assertEqual(code, 0)
        self.assertEqual(runner.call_args.kwargs["env"]["WEB_APP_IMAGE"], web_image)

    def test_resolved_credentials_are_never_printed(self):
        """Even a successful validation must not print its resolved secret values."""
        raw = configuration(uri="mongodb+srv://user:SECRET@example.mongodb.net/")
        code, out, err, _ = self.invoke(
            extra=["--dry-run"],
            side_effect=[subprocess.CompletedProcess([], 0, raw, "")],
        )
        self.assertEqual(code, 0)
        self.assertNotIn("SECRET", out + err)

    def test_release_image_accepts_version_tags_and_digests(self):
        """Support Docker Hub, registry ports, and immutable digest references."""
        for image in [
            IMAGE,
            "localhost:5000/team/api:v1.2",
            "example/api@sha256:" + "a" * 64,
        ]:
            with self.subTest(image=image):
                self.assertEqual(deploy.release_image(image), image)

    def test_invalid_cli_arguments_exit_without_docker(self):
        """Reject ambiguous images, mutable latest, injection text and invalid waits."""
        bad = [
            ["--image", image]
            for image in [
                "example/api",
                "example/api:latest",
                "https://example/api:v1",
                "example/api:v1;echo",
                "example/api@sha256:bad",
                "example api:v1",
            ]
        ]
        bad += [
            ["--image", IMAGE, "--wait-timeout", value]
            for value in ["0", "3601", "bad"]
        ]
        bad += [["--image", IMAGE, "--project", "Bad/Project"]]
        bad = [argv + ["--web-image", WEB_IMAGE] for argv in bad]
        bad += [["--image", IMAGE]]
        bad += [
            ["--image", IMAGE, "--web-image", image]
            for image in [
                "example/web-app",
                "example/web-app:latest",
                "example/web-app@sha256:bad",
            ]
        ]
        for argv in bad:
            with self.subTest(argv=argv), patch.object(
                deploy.subprocess, "run"
            ) as runner:
                with redirect_stderr(io.StringIO()), self.assertRaises(
                    SystemExit
                ) as error:
                    deploy.main(argv)
                self.assertEqual(error.exception.code, 2)
                runner.assert_not_called()


class HttpsDeploymentTests(DeploymentTestCase):
    """Verify the optional proxy does not change the default two-service deployment."""

    def https_configuration(self, **changes):
        """Use dummy public-shaped domains without making network requests."""
        settings = json.loads(configuration())
        settings["services"]["reverse-proxy"] = {
            "environment": {
                "APP_DOMAIN": "recipes.byteme.org",
                "API_DOMAIN": "api.byteme.org",
                "ACME_EMAIL": "ops@byteme.org",
                **changes,
            }
        }
        return json.dumps(settings)

    def https_invoke(self, extra=None, **changes):
        """Return resolved proxy settings before any mocked pull/start commands."""
        return self.invoke(
            extra=["--https"] + (extra or []),
            side_effect=[
                subprocess.CompletedProcess(
                    [], 0, self.https_configuration(**changes), ""
                ),
                subprocess.CompletedProcess([], 0, "", ""),
                subprocess.CompletedProcess([], 0, "", ""),
            ],
        )

    def test_https_pulls_and_starts_proxy_after_configuration_validation(self):
        """The override and proxy are included only when HTTPS is requested."""
        code, out, err, runner = self.https_invoke()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("verify public HTTPS", out)
        self.assertEqual(runner.call_count, 3)
        for call in runner.call_args_list:
            self.assertIn(str(deploy.ROOT / "docker-compose.https.yml"), call.args[0])
        self.assertEqual(
            runner.call_args_list[1].args[0][-4:],
            ["pull", "recommender", "web-app", "reverse-proxy"],
        )
        self.assertEqual(
            runner.call_args.args[0][-3:], ["recommender", "web-app", "reverse-proxy"]
        )

    def test_https_dry_run_does_not_pull_or_start_proxy(self):
        """Dry runs validate domains and contact email without certificate requests."""
        code, out, _, runner = self.https_invoke(extra=["--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(runner.call_count, 1)
        self.assertNotIn("Reverse proxy is running", out)

    def test_https_rejects_invalid_or_example_domains(self):
        """Reject IP addresses, protocols, paths, wildcards and local/example names."""
        for domain in [
            None,
            "",
            "localhost",
            "127.0.0.1",
            "::1",
            "app.local",
            "app.internal",
            "recipes.example.com",
            "https://recipes.byteme.org",
            "app.byteme.org/path",
            "app.byteme.org:443",
            "*.byteme.org",
            "app.byteme.test",
            "bad label.byteme.org",
            "-bad.byteme.org",
            "a" * 64 + ".org",
            "x." * 130 + "org",
        ]:
            with self.subTest(domain=domain):
                code, _, err, runner = self.https_invoke(APP_DOMAIN=domain)
                self.assertEqual(code, 1)
                self.assertIn("Invalid HTTPS settings", err)
                self.assertEqual(runner.call_count, 1)

    def test_https_requires_distinct_hostnames(self):
        """Case differences must not configure both routes for the same host."""
        code, _, err, runner = self.https_invoke(API_DOMAIN="Recipes.ByteMe.Org")
        self.assertEqual(code, 1)
        self.assertIn("distinct APP_DOMAIN/API_DOMAIN", err)
        self.assertEqual(runner.call_count, 1)

    def test_https_rejects_invalid_or_example_email(self):
        """Do not pass copied placeholders or malformed email into Caddy config."""
        for email in [
            None,
            "",
            "no-at-sign",
            "admin@example.com",
            "admin@localhost",
            "admin@byteme.org\n}",
        ]:
            with self.subTest(email=email):
                code, _, err, runner = self.https_invoke(ACME_EMAIL=email)
                self.assertEqual(code, 1)
                self.assertIn("Invalid HTTPS settings", err)
                self.assertEqual(runner.call_count, 1)

    def test_https_requires_proxy_settings(self):
        """Stale Compose output must fail instead of deploying without the proxy."""
        code, _, err, runner = self.invoke(
            extra=["--https"],
            side_effect=[subprocess.CompletedProcess([], 0, configuration(), "")],
        )
        self.assertEqual(code, 1)
        self.assertIn("Invalid HTTPS settings", err)
        self.assertEqual(runner.call_count, 1)

    def test_https_requires_all_configuration_files(self):
        """A missing Caddyfile fails before Docker can create an empty mount directory."""
        root = Path(self.temp.name)
        (root / "docker-compose.deploy.yml").touch()
        with patch.object(deploy, "ROOT", root):
            code, _, err, runner = self.invoke(extra=["--https"])
        self.assertEqual(code, 1)
        self.assertIn("proxy configuration is missing", err)
        runner.assert_not_called()

    def test_https_skip_pull_starts_all_three_cached_services(self):
        """Offline mode still waits for proxy and application health checks."""
        code, _, _, runner = self.https_invoke(extra=["--skip-pull"])
        self.assertEqual(code, 0)
        self.assertEqual(runner.call_count, 2)
        self.assertEqual(
            runner.call_args.args[0][-3:], ["recommender", "web-app", "reverse-proxy"]
        )


if __name__ == "__main__":
    unittest.main()
