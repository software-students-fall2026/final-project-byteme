"""Exercise remote release guards with fake Git, Docker and Python commands."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "deploy_remote.sh"
SHA = "a" * 40


class RemoteDeploymentTests(unittest.TestCase):
    """No SSH connection, cloud credentials or real Docker operations are used."""

    def setUp(self):
        # unittest owns cleanup through enterContext, including setup failures.
        # pylint: disable-next=consider-using-with
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / ".git").mkdir()
        (self.root / ".env.deploy").write_text("private-settings\n")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "calls"
        self.environment = dict(
            os.environ,
            PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
            BYTEME_DEPLOY_DIR=str(self.root),
            CALL_LOG=str(self.log),
            CURRENT_SHA=SHA,
        )
        self.command(
            "git",
            """printf 'git %s\\n' "$*" >> "$CALL_LOG"
case "$1" in
  diff) exit "${DIRTY:-0}" ;;
  fetch) exit "${FETCH_FAIL:-0}" ;;
  rev-parse) printf '%s\\n' "$CURRENT_SHA" ;;
  checkout) exit "${CHECKOUT_FAIL:-0}" ;;
esac
""",
        )
        self.command(
            "python3",
            """printf 'python3 %s\\n' "$*" >> "$CALL_LOG"
exit "${DEPLOY_FAIL:-0}"
""",
        )
        self.command(
            "docker",
            """printf 'docker %s\\n' "$*" >> "$CALL_LOG"
# Simulate sensitive Docker output: it must never reach the SSH caller.
printf 'private-settings\\n'
exit "${PROXY_FAIL:-0}"
""",
        )
        # macOS has no flock by default. Real lock behavior is supplied by Ubuntu.
        self.command("flock", 'exit "${LOCK_FAIL:-0}"\n')

    def command(self, name, body):
        """Install a deterministic command double."""
        path = self.bin / name
        path.write_text("#!/usr/bin/env bash\n" + body)
        path.chmod(0o700)

    def run_script(self, release=SHA, namespace="team", **settings):
        """Run the actual shell entrypoint against an isolated fixture."""
        return subprocess.run(
            ["bash", str(SCRIPT), release, namespace],
            env=dict(self.environment, **settings),
            capture_output=True,
            text=True,
            check=False,
        )

    def calls(self):
        """Return command history, if execution reached an external command."""
        return self.log.read_text() if self.log.exists() else ""

    def test_success_uses_matching_images_and_preserves_private_file(self):
        """The tested SHA selects both images without exposing or replacing secrets."""
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls()
        self.assertIn(f"checkout --quiet --detach {SHA}", calls)
        self.assertIn(f"--image team/byteme-recommender:{SHA}", calls)
        self.assertIn(f"--web-image team/byteme-web-app:{SHA}", calls)
        self.assertIn("--https --wait-timeout 180", calls)
        self.assertLess(calls.index("python3"), calls.index("docker"))
        self.assertIn("--force-recreate --wait --wait-timeout 90 reverse-proxy", calls)
        self.assertNotIn("private-settings", result.stdout + result.stderr)
        self.assertEqual((self.root / ".env.deploy").read_text(), "private-settings\n")

    def test_invalid_release_and_namespace_never_run_commands(self):
        """Reject malformed inputs before any server command."""
        for release, namespace in [("main", "team"), (SHA, "team;whoami")]:
            with self.subTest(release=release, namespace=namespace):
                result = self.run_script(release, namespace)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(self.calls(), "")

    def test_missing_private_file_stops_before_git(self):
        """Never deploy without explicit private server settings."""
        (self.root / ".env.deploy").unlink()
        self.assertNotEqual(self.run_script().returncode, 0)
        self.assertEqual(self.calls(), "")

    def test_lock_failure_stops_before_git(self):
        """Lock acquisition must succeed before checking out code."""
        self.assertNotEqual(self.run_script(LOCK_FAIL="1").returncode, 0)
        self.assertEqual(self.calls(), "")

    def test_dirty_server_refuses_checkout_and_deployment(self):
        """Local tracked edits must not be silently replaced."""
        self.assertNotEqual(self.run_script(DIRTY="1").returncode, 0)
        self.assertNotIn("fetch", self.calls())
        self.assertNotIn("python3", self.calls())

    def test_failed_fetch_stops_before_checkout(self):
        """Do not deploy based on a stale remote reference."""
        self.assertNotEqual(self.run_script(FETCH_FAIL="1").returncode, 0)
        self.assertNotIn("checkout", self.calls())

    def test_superseded_release_does_not_change_server(self):
        """A delayed workflow must not replace a newer main revision."""
        result = self.run_script(CURRENT_SHA="b" * 40)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Skipping superseded", result.stdout)
        self.assertNotIn("checkout", self.calls())
        self.assertNotIn("python3", self.calls())

    def test_failed_checkout_does_not_deploy(self):
        """An unsuccessful code update must stop service changes."""
        self.assertNotEqual(self.run_script(CHECKOUT_FAIL="1").returncode, 0)
        self.assertNotIn("python3", self.calls())

    def test_failed_deployment_does_not_refresh_proxy_or_report_success(self):
        """Do not restart the proxy after an application deployment failure."""
        result = self.run_script(DEPLOY_FAIL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("docker", self.calls())
        self.assertNotIn("Production updated", result.stdout)

    def test_proxy_failure_hides_sensitive_output_and_cleans_tempfile(self):
        """Docker diagnostics stay private even when proxy refresh fails."""
        result = self.run_script(PROXY_FAIL="1", TMPDIR=str(self.root))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Proxy refresh failed", result.stderr)
        self.assertNotIn("private-settings", result.stdout + result.stderr)
        self.assertNotIn("Production updated", result.stdout)
        self.assertEqual(list(self.root.glob("tmp.*")), [])


if __name__ == "__main__":
    unittest.main()
