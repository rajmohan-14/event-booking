"""Serve the built React app from the API's own origin (ADR-023).

With FRONTEND_DIST set, one service answers both the API and the app, so the browser
session works exactly as designed: HttpOnly __Host- cookies with SameSite=Lax, and the
CSRF and Origin checks, with no cross-site exceptions. Rules:

- Routes registered before this one (/api, /health, /docs, /openapi.json) always win.
- An unknown /api path is a problem-details 404, never the app.
- A file that exists inside the build is served as it is.
- A path that looks like a file (has an extension) but does not exist is a 404, so a broken
  build shows up as missing assets rather than as a page that never loads.
- Any other path is an app route (/events/<id>, /bookings, ...): it gets index.html, so a
  refresh or a direct link works. index.html is sent with "Cache-Control: no-cache" because
  it names the hashed assets of the current build.
- Nothing outside the build folder is ever served.
"""

from pathlib import Path, PurePosixPath

from fastapi import FastAPI
from fastapi.responses import FileResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

API_PREFIX = "api"


def mount_frontend(app: FastAPI, dist: Path) -> None:
    root = dist.resolve()
    index = root / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def serve_app(path: str) -> FileResponse:
        if path == API_PREFIX or path.startswith(f"{API_PREFIX}/"):
            raise StarletteHTTPException(status_code=404)
        if path:
            candidate = (root / path).resolve()
            if candidate.is_relative_to(root) and candidate.is_file():
                return FileResponse(candidate)
            if PurePosixPath(path).suffix:
                raise StarletteHTTPException(status_code=404)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
