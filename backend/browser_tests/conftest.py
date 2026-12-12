"""Real-browser tests: the app over HTTPS, attacker sites, and Chromium (ADR-023).

Kept apart from tests/ because they need a browser. Run from backend/:

    python -m playwright install chromium      # once; or set BROWSER_EXECUTABLE
    python -m pytest browser_tests

BROWSER_EXECUTABLE may point at an installed Chrome or Chromium instead of Playwright's.
TEST_DATABASE_URL is used as in the main suite; the schema is rebuilt from the migrations.

Hosts, all resolved to 127.0.0.1 by Chromium itself (no /etc/hosts changes):
  app.lumen.test   the real app, HTTPS, COOKIE_SECURE=true (the __Host- cookies)
  evil.lumen.test  an attacker on a sibling subdomain: same site, so SameSite does not help
  attacker.test    an attacker on an unrelated site
The TLS certificate is generated per run with the openssl command.
"""

import os
import socket
import ssl
import subprocess
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from playwright.sync_api import Browser, sync_playwright
from sqlalchemy import create_engine, text

from app.core.config import Settings
from app.main import create_app

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5433/event_booking_test",
)
BACKEND_DIR = Path(__file__).resolve().parents[1]
HOSTS = ("app.lumen.test", "evil.lumen.test", "attacker.test")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


@pytest.fixture(scope="session")
def certificate(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, str]:
    folder = tmp_path_factory.mktemp("tls")
    cert, key = folder / "cert.pem", folder / "key.pem"
    san = ",".join(f"DNS:{host}" for host in HOSTS)
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-keyout", str(key), "-out", str(cert), "-subj", "/CN=lumen.test",
            "-addext", f"subjectAltName={san}",
        ],
        check=True,
        capture_output=True,
    )  # fmt: skip
    return str(cert), str(key)


@pytest.fixture(scope="session")
def database() -> Iterator[str]:
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.attributes["database_url"] = TEST_DATABASE_URL
    alembic_config.attributes["configure_logger"] = False
    command.upgrade(alembic_config, "head")
    yield TEST_DATABASE_URL
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE users, events, bookings RESTART IDENTITY CASCADE"))
    engine.dispose()


@pytest.fixture(scope="session")
def app_url(database: str, certificate: tuple[str, str]) -> Iterator[str]:
    """The real app, served over HTTPS as https://app.lumen.test:<port>."""
    cert, key = certificate
    settings = Settings(environment="development", database_url=database, _env_file=None)
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(settings),
            host="127.0.0.1",
            port=port,
            ssl_certfile=cert,
            ssl_keyfile=key,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("the app did not start")
        time.sleep(0.05)
    yield f"https://app.lumen.test:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@dataclass(frozen=True)
class AttackPage:
    """A page on an attacker's host that submits a form to `target` as soon as it loads.

    A form POST is a "simple" request: the browser sends it, with cookies where SameSite
    allows, without asking the target first (no CORS preflight). It is the classic CSRF.
    """

    base: str

    def url(self, target: str) -> str:
        return f"{self.base}/attack?target={target}"


class _AttackHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (http.server's naming)
        from urllib.parse import parse_qs, urlparse

        query = parse_qs(urlparse(self.path).query)
        if "target" not in query:  # e.g. /favicon.ico
            self.send_response(404)
            self.end_headers()
            return
        target = query["target"][0]
        page = (
            f'<form id="f" method="POST" action="{target}"></form>'
            '<script>document.getElementById("f").submit()</script>'
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(page.encode())

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture(scope="session")
def attack_port(certificate: tuple[str, str]) -> Iterator[int]:
    cert, key = certificate
    port = _free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), _AttackHandler)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield port
    server.shutdown()


@pytest.fixture(scope="session")
def sibling_attacker(attack_port: int) -> AttackPage:
    return AttackPage(f"https://evil.lumen.test:{attack_port}")


@pytest.fixture(scope="session")
def cross_site_attacker(attack_port: int) -> AttackPage:
    return AttackPage(f"https://attacker.test:{attack_port}")


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        launched = playwright.chromium.launch(
            executable_path=os.getenv("BROWSER_EXECUTABLE") or None,
            args=[
                "--host-resolver-rules=" + ", ".join(f"MAP {h} 127.0.0.1" for h in HOSTS),
                "--no-proxy-server",  # every host here is local
            ],
        )
        yield launched
        launched.close()
