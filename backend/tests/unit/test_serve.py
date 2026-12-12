"""`python -m app.serve`: the supported way to start the server (ADR-023)."""

import pytest
import uvicorn

from app import serve


def test_the_command_line_starts_a_server_without_uvicorns_proxy_trust(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started: list[uvicorn.Config] = []
    monkeypatch.setattr(uvicorn.Server, "run", lambda self, *a, **k: started.append(self.config))

    serve.main(["--host", "0.0.0.0", "--port", "9001"])

    [config] = started
    assert (config.host, config.port) == ("0.0.0.0", 9001)
    assert config.proxy_headers is False


def test_by_default_it_listens_on_localhost_port_8000(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[uvicorn.Config] = []
    monkeypatch.setattr(uvicorn.Server, "run", lambda self, *a, **k: started.append(self.config))

    serve.main([])

    assert (started[0].host, started[0].port) == ("127.0.0.1", 8000)
