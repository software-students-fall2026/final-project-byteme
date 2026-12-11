"""Exercise smoke-test requests, contract failures and CLI exit codes."""

import copy
import io
import json
import socket
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from tools import smoke_test


def responses():
    """A recipe ID is intentionally different from the bundled sample IDs."""
    return [
        {"status": "ok"},
        {"status": "ready"},
        {
            "count": 1,
            "results": [
                {"recipe_id": 91, "name": "toast", "missing_ingredients": ["bread"]}
            ],
        },
        {
            "recipe_id": 91,
            "name": "toast",
            "steps": ["toast bread"],
            "ingredients_normalized": ["egg", "bread"],
        },
        {"recipe_count": 1, "items": [{"ingredient": "bread", "used_in": ["toast"]}]},
    ]


class SmokeTests(unittest.TestCase):
    """Failure paths stop early and never report a false success."""

    def invoke(self, bodies=None, argv=None, error=None):
        """Run the CLI with controlled HTTP responses and captured output."""
        if bodies is None:
            bodies = responses()
        encoded = [io.BytesIO(json.dumps(body).encode()) for body in bodies]
        out, err = io.StringIO(), io.StringIO()
        with patch.object(
            smoke_test, "urlopen", side_effect=error or encoded
        ) as opener:
            with redirect_stdout(out), redirect_stderr(err):
                code = smoke_test.main(argv or [])
        return code, out.getvalue(), err.getvalue(), opener

    def test_success_follows_returned_recipe_and_passes_ingredients(self):
        """The CLI follows a real result instead of hardcoding a sample recipe ID."""
        code, out, err, opener = self.invoke(
            argv=[
                "--base-url",
                "https://example.test/api/",
                "--ingredients",
                "egg",
                "milk",
            ]
        )
        self.assertEqual((code, err), (0, ""))
        self.assertIn("5 checks", out)
        requests = [call.args[0] for call in opener.call_args_list]
        self.assertEqual(
            [request.full_url for request in requests],
            [
                "https://example.test/api" + path
                for path in [
                    "/health",
                    "/ready",
                    "/recommendations",
                    "/recipes/91",
                    "/shopping-list",
                ]
            ],
        )
        self.assertEqual(
            [request.get_method() for request in requests],
            ["GET", "GET", "POST", "GET", "POST"],
        )
        self.assertEqual(
            json.loads(requests[2].data),
            {"ingredients": ["egg", "milk"], "limit": 1, "assume_pantry": False},
        )
        self.assertEqual(
            json.loads(requests[4].data),
            {"recipe_ids": [91], "have": ["egg", "milk"], "assume_pantry": False},
        )

    def test_timeout_is_passed_to_every_request(self):
        """The configured timeout applies to all five outbound requests."""
        _, _, _, opener = self.invoke(argv=["--timeout", "0.25"])
        self.assertEqual(len(opener.call_args_list), 5)
        self.assertTrue(
            all(call.kwargs["timeout"] == 0.25 for call in opener.call_args_list)
        )

    def test_service_status_failures(self):
        """Liveness and readiness have different expected status values."""
        for index in [0, 1]:
            with self.subTest(index=index):
                bodies = responses()
                bodies[index] = {"status": "not ready"}
                code, out, err, opener = self.invoke(bodies)
                self.assertEqual(code, 1)
                self.assertIn("unexpected service status", err)
                self.assertNotIn("smoke test passed", out)
                self.assertEqual(opener.call_count, index + 1)

    def test_empty_database_is_a_failure(self):
        """A reachable but empty API cannot pass the complete application check."""
        bodies = responses()
        bodies[2] = {"count": 0, "results": []}
        code, _, err, opener = self.invoke(bodies)
        self.assertEqual(code, 1)
        self.assertIn("import data or choose other ingredients", err)
        self.assertEqual(opener.call_count, 3)

    def test_invalid_recommendation_responses(self):
        """Malformed results and inconsistent counts are rejected."""
        invalid = [
            {},
            {"results": "wrong"},
            {"count": 2, "results": [{}]},
            {"count": 1, "results": [None]},
            {
                "count": 1,
                "results": [
                    {"recipe_id": True, "name": "toast", "missing_ingredients": []}
                ],
            },
            {
                "count": 1,
                "results": [{"recipe_id": 91, "name": "", "missing_ingredients": []}],
            },
            {
                "count": 1,
                "results": [
                    {"recipe_id": 91, "name": "toast", "missing_ingredients": None}
                ],
            },
        ]
        for bad in invalid:
            with self.subTest(bad=bad):
                bodies = responses()
                bodies[2] = bad
                code, _, err, opener = self.invoke(bodies)
                self.assertEqual(code, 1)
                self.assertIn("/recommendations:", err)
                self.assertEqual(opener.call_count, 3)

    def test_invalid_recipe_detail(self):
        """Wrong identity and absent instructions or ingredients fail verification."""
        for change in [
            {"recipe_id": 7},
            {"name": "wrong"},
            {"steps": []},
            {"steps": [7]},
            {"ingredients_normalized": None},
        ]:
            with self.subTest(change=change):
                bodies = responses()
                bodies[3].update(change)
                code, _, err, opener = self.invoke(bodies)
                self.assertEqual(code, 1)
                self.assertIn("/recipes:", err)
                self.assertEqual(opener.call_count, 4)

    def test_invalid_shopping_list(self):
        """Detect missing items, duplicates and incorrect recipe references."""
        invalid = [
            {},
            {"recipe_count": 2, "items": []},
            {"recipe_count": 1, "items": []},
            {"recipe_count": 1, "items": [None]},
            {"recipe_count": 1, "items": [{"ingredient": "", "used_in": ["toast"]}]},
            {
                "recipe_count": 1,
                "items": [{"ingredient": "bread", "used_in": ["wrong"]}],
            },
            {
                "recipe_count": 1,
                "items": [{"ingredient": "bread", "used_in": ["toast"]}] * 2,
            },
            {
                "recipe_count": 1,
                "items": [{"ingredient": "milk", "used_in": ["toast"]}],
            },
        ]
        for bad in invalid:
            with self.subTest(bad=bad):
                bodies = responses()
                bodies[4] = bad
                code, out, err, _ = self.invoke(bodies)
                self.assertEqual(code, 1)
                self.assertIn("/shopping-list:", err)
                self.assertNotIn("smoke test passed", out)

    def test_no_missing_ingredients_is_valid(self):
        """An empty shopping list is correct when all ingredients are owned."""
        bodies = responses()
        bodies[2]["results"][0]["missing_ingredients"] = []
        bodies[4]["items"] = []
        self.assertEqual(self.invoke(bodies)[0], 0)

    def test_transport_errors_are_reported_without_private_details(self):
        """HTTP errors, DNS failures and timeouts produce exit code 1."""
        failures = [
            HTTPError("https://private.test", 503, "secret", {}, None),
            URLError("secret"),
            socket.timeout("secret"),
            OSError("secret"),
        ]
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                code, out, err, opener = self.invoke(error=failure)
                self.assertEqual(code, 1)
                self.assertNotIn("secret", out + err)
                self.assertIn("FAIL /health:", err)
                self.assertEqual(opener.call_count, 1)

    def test_invalid_json_and_nonobject_body(self):
        """HTML error pages, invalid encoding, and JSON arrays fail clearly."""
        for body in [b"<html>error</html>", b"\xff", b"[]", b"null"]:
            with self.subTest(body=body):
                with patch.object(smoke_test, "urlopen", return_value=io.BytesIO(body)):
                    with self.assertRaises(smoke_test.SmokeFailure):
                        smoke_test.request_json("http://localhost", "/health", 1)

    def test_invalid_arguments_exit_before_network_access(self):
        """Bad URLs, timeouts, and blank ingredients fail with CLI exit code 2."""
        invalid = [
            ["--base-url", value]
            for value in [
                "ftp://example.test",
                "http://",
                "https://user:secret@example.test",
                "https://example.test/?token=secret",
                "https://example.test/#fragment",
                "http://example.test:bad",
                "http://example.test:0",
                "http://exam ple.test",
            ]
        ] + [["--timeout", value] for value in ["0", "-1", "nan", "inf", "bad"]]
        invalid += [["--ingredients", "  "]]
        for argv in invalid:
            with self.subTest(argv=argv), patch.object(smoke_test, "urlopen") as opener:
                with redirect_stderr(io.StringIO()), self.assertRaises(
                    SystemExit
                ) as error:
                    smoke_test.main(argv)
                self.assertEqual(error.exception.code, 2)
                opener.assert_not_called()


class HttpIntegrationTests(unittest.TestCase):
    """Use a real local HTTP server to exercise urllib request serialization."""

    def test_complete_flow_over_http(self):
        """Custom route prefixes and POST bodies survive an actual HTTP exchange."""
        pending = copy.deepcopy(responses())
        seen = []

        class Handler(BaseHTTPRequestHandler):
            """Respond to exactly the expected five requests."""

            def do_GET(self):  # pylint: disable=invalid-name
                """Record the request and send the next response."""
                size = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(size)) if size else None
                seen.append((self.command, self.path, body))
                data = json.dumps(pending.pop(0)).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_POST = do_GET

            def log_message(self, *_args):
                """Keep test output quiet."""

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with redirect_stdout(io.StringIO()):
                    code = smoke_test.main(
                        [
                            "--base-url",
                            f"http://127.0.0.1:{server.server_port}/api",
                            "--ingredients",
                            "egg",
                        ]
                    )
                self.assertEqual(code, 0)
                self.assertEqual(len(seen), 5)
                self.assertEqual(seen[3][:2], ("GET", "/api/recipes/91"))
                self.assertEqual(seen[4][2]["have"], ["egg"])
                self.assertEqual(seen[4][2]["recipe_ids"], [91])
            finally:
                server.shutdown()
                worker.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
