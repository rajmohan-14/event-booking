"""Run the API server: python -m app.serve [--host HOST] [--port PORT]

The supported way to start the app (ADR-023). Unlike a bare `uvicorn app.main:app`, it turns
uvicorn's own proxy-header handling off: uvicorn would otherwise believe X-Forwarded-Proto
and X-Forwarded-For from 127.0.0.1 (or FORWARDED_ALLOW_IPS) whatever the app is configured
with. Forwarded headers are then trusted in exactly one place: the app's TRUSTED_PROXIES.
"""

import argparse
from collections.abc import Sequence

import uvicorn


def server_config(*, host: str, port: int) -> uvicorn.Config:
    return uvicorn.Config(
        "app.main:create_app",
        factory=True,  # settings are read when the server starts, not at import time
        host=host,
        port=port,
        proxy_headers=False,  # see the module docstring
        access_log=False,  # the app logs every request itself, as JSON
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.serve")
    parser.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 in a container")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    uvicorn.Server(server_config(host=args.host, port=args.port)).run()


if __name__ == "__main__":
    main()
