"""Verify production proxy routes with private-CA TLS on an isolated Docker network."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
WEB_HOST = "web.byteme.test"
API_HOST = "api.byteme.test"
BACKEND = """import json, os
from http.server import BaseHTTPRequestHandler, HTTPServer
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        size = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(size).decode() if size else ""
        result = {"service": os.environ["SERVICE"], "path": self.path,
                  "body": body, "proto": self.headers.get("X-Forwarded-Proto"),
                  "ssl": self.headers.get("X-Forwarded-Ssl"),
                  "protocol": self.headers.get("X-Forwarded-Protocol")}
        data = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    do_POST = do_GET
HTTPServer(("0.0.0.0", int(os.environ["PORT"])), Handler).serve_forever()
"""


CLIENT = """import http.client, json, socket, ssl, sys
parameters = json.loads(sys.argv[1])
class TLSConnection(http.client.HTTPSConnection):
    def connect(self):
        connection = socket.create_connection(("reverse-proxy", 443), timeout=10)
        self.sock = self._context.wrap_socket(connection, server_hostname=self.host)
if parameters["tls"]:
    context = ssl.create_default_context(cafile="/tmp/byteme-test-root.crt")
    connection = TLSConnection(parameters["host"], context=context, timeout=10)
else:
    connection = http.client.HTTPConnection("reverse-proxy", 80, timeout=10)
headers = {"Host": parameters["host"], **parameters["headers"]}
connection.request("POST" if parameters["body"] else "GET", parameters["path"], body=parameters["body"], headers=headers)
response = connection.getresponse()
print(json.dumps({"status": response.status, "headers": dict(response.getheaders()), "body": response.read().decode()}))
connection.close()
"""


class ProxyIntegrationTests(unittest.TestCase):
    """Test real Caddy behavior; tiny echo servers stand in for the two upstreams."""

    @classmethod
    def run_command(cls, command, check=True):
        """All Compose inputs are dummy values, never local private env files."""
        result = subprocess.run(
            command,
            cwd=ROOT,
            env=cls.environment,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        if check and result.returncode:
            raise RuntimeError(f"Test command failed: {result.stderr}")
        return result

    @classmethod
    def setUpClass(cls):
        cls.project = "byteme-tls-test-" + uuid.uuid4().hex[:10]
        cls.containers = []
        cls.temp = tempfile.TemporaryDirectory(prefix="byteme-tls-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.directory = Path(cls.temp.name)
        cls.environment = dict(
            os.environ,
            RECOMMENDER_IMAGE="example/api:config-check",
            WEB_APP_IMAGE="example/web:config-check",
            MONGO_URI="mongodb://unused:27017",
            APP_DOMAIN=WEB_HOST,
            API_DOMAIN=API_HOST,
            ACME_EMAIL="ci@example.com",
        )
        cls.addClassCleanup(cls.cleanup_containers)
        compose = [
            "docker",
            "compose",
            "--env-file",
            "env.deploy.example",
            "--file",
            "docker-compose.deploy.yml",
            "--file",
            "docker-compose.https.yml",
            "config",
            "--format",
            "json",
        ]
        cls.model = json.loads(cls.run_command(compose).stdout)
        cls.proxy_image = cls.model["services"]["reverse-proxy"]["image"]
        for image in (cls.proxy_image, "python:3.12-alpine"):
            cls.run_command(["docker", "pull", image])

        proxy_dir = ROOT / "deployment/proxy"
        production = cls.run_command(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--env",
                "APP_DOMAIN=" + WEB_HOST,
                "--env",
                "API_DOMAIN=" + API_HOST,
                "--env",
                "ACME_EMAIL=ci@example.com",
                "--mount",
                f"type=bind,source={proxy_dir},target=/etc/caddy,readonly",
                cls.proxy_image,
                "caddy",
                "adapt",
                "--config",
                "/etc/caddy/Caddyfile",
            ]
        )
        cls.production_config = json.loads(production.stdout)
        # Only the test copy changes issuers. The production routes are unchanged.
        content = (proxy_dir / "Caddyfile").read_text()
        (cls.directory / "Caddyfile").write_text(
            content.replace("{\n", "{\n\tlocal_certs\n", 1)
        )
        shutil.copy2(proxy_dir / "routes.caddy", cls.directory / "routes.caddy")
        (cls.directory / "backend.py").write_text(BACKEND)
        cls.run_command(["docker", "network", "create", "--internal", cls.project])
        for name, port in (("web-app", 5000), ("recommender", 8000)):
            container = cls.project + "-" + name
            cls.containers.append(container)
            cls.run_command(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--detach",
                    "--name",
                    container,
                    "--network",
                    cls.project,
                    "--network-alias",
                    name,
                    "--env",
                    "SERVICE=" + name,
                    "--env",
                    "PORT=" + str(port),
                    "--mount",
                    f"type=bind,source={cls.directory / 'backend.py'},target=/backend.py,readonly",
                    "python:3.12-alpine",
                    "python",
                    "/backend.py",
                ]
            )
        cls.proxy = cls.project + "-proxy"
        cls.containers.append(cls.proxy)
        cls.run_command(
            [
                "docker",
                "run",
                "--rm",
                "--detach",
                "--name",
                cls.proxy,
                "--network",
                cls.project,
                "--network-alias",
                "reverse-proxy",
                "--env",
                "APP_DOMAIN=" + WEB_HOST,
                "--env",
                "API_DOMAIN=" + API_HOST,
                "--env",
                "ACME_EMAIL=ci@example.com",
                "--mount",
                f"type=bind,source={cls.directory},target=/etc/caddy,readonly",
                cls.proxy_image,
            ]
        )
        root = cls.directory / "root.crt"
        for _attempt in range(60):
            copied = cls.run_command(
                [
                    "docker",
                    "cp",
                    cls.proxy + ":/data/caddy/pki/authorities/local/root.crt",
                    str(root),
                ],
                check=False,
            )
            if not copied.returncode:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("Local test certificate authority did not start")
        cls.client = cls.project + "-web-app"
        cls.run_command(
            ["docker", "cp", str(root), cls.client + ":/tmp/byteme-test-root.crt"]
        )
        for _attempt in range(60):
            try:
                response = cls.request(WEB_HOST, "/")
                if response["status"] == 200:
                    break
            except RuntimeError:
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("Local TLS proxy did not become ready")

    @classmethod
    def cleanup_containers(cls):
        for container in reversed(cls.containers):
            cls.run_command(["docker", "stop", "--time", "1", container], check=False)
        cls.run_command(["docker", "network", "rm", cls.project], check=False)

    @classmethod
    def request(cls, host, path, body=None, headers=None, tls=True):
        """Run a certificate-verifying client inside the isolated test network."""
        parameters = {
            "host": host,
            "path": path,
            "body": body,
            "headers": headers or {},
            "tls": tls,
        }
        response = cls.run_command(
            [
                "docker",
                "exec",
                cls.client,
                "python",
                "-c",
                CLIENT,
                json.dumps(parameters),
            ]
        )
        return json.loads(response.stdout)

    def test_production_has_public_tls_and_persistent_storage(self):
        """Production uses ACME; only the in-memory test copy uses private certificates."""
        policies = self.production_config["apps"]["tls"]["automation"]["policies"]
        self.assertTrue(
            all(
                issuer["module"] == "acme"
                for policy in policies
                for issuer in policy["issuers"]
            )
        )
        proxy = self.model["services"]["reverse-proxy"]
        self.assertEqual({port["target"] for port in proxy["ports"]}, {80, 443})
        self.assertTrue(
            {"/data", "/config"}.issubset(
                {
                    mount["target"]
                    for mount in proxy["volumes"]
                    if mount["type"] == "volume"
                }
            )
        )
        for name in ("web-app", "recommender"):
            self.assertEqual(proxy["depends_on"][name]["condition"], "service_healthy")
            self.assertTrue(
                all(
                    port["host_ip"] == "127.0.0.1"
                    for port in self.model["services"][name]["ports"]
                )
            )

    def test_http_redirect_preserves_host_path_and_query(self):
        """Both sites redirect to HTTPS rather than serve application data over HTTP."""
        for host in (WEB_HOST, API_HOST):
            with self.subTest(host=host):
                response = self.request(host, "/recipe/2?x=1", tls=False)
                self.assertEqual(response["status"], 308)
                self.assertEqual(
                    response["headers"]["Location"], f"https://{host}/recipe/2?x=1"
                )

    def test_proxy_healthcheck_command_works(self):
        """Compose's actual health command succeeds without publishing the admin API."""
        command = self.model["services"]["reverse-proxy"]["healthcheck"]["test"]
        self.assertEqual(command[0], "CMD")
        self.run_command(["docker", "exec", self.proxy] + command[1:])

    def test_tls_routes_web_and_api_without_rewriting_paths(self):
        """Certificate-verified TLS requests reach the correct service and route."""
        for host, service, path in [
            (WEB_HOST, "web-app", "/recipe/2"),
            (API_HOST, "recommender", "/docs"),
            (API_HOST, "recommender", "/openapi.json"),
        ]:
            with self.subTest(host=host, path=path):
                response = self.request(host, path)
                self.assertEqual(response["status"], 200)
                self.assertEqual(json.loads(response["body"])["service"], service)
                self.assertEqual(json.loads(response["body"])["path"], path)

    def test_post_body_and_secure_forwarding_are_preserved(self):
        """The proxy preserves form bodies and replaces spoofed protocol metadata."""
        response = self.request(
            WEB_HOST,
            "/shopping-list",
            body="recipe_ids=1&have=egg",
            headers={
                "X-Forwarded-Proto": "http",
                "X-Forwarded-Ssl": "off",
                "X-Forwarded-Protocol": "http",
            },
        )
        data = json.loads(response["body"])
        self.assertEqual(response["status"], 200)
        self.assertEqual(data["body"], "recipe_ids=1&have=egg")
        self.assertEqual(data["proto"], "https")
        self.assertIsNone(data["ssl"])
        self.assertIsNone(data["protocol"])


if __name__ == "__main__":
    unittest.main()
