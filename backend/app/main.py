"""Application factory."""

from fastapi import FastAPI

from app.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a configured FastAPI application.

    Taking ``settings`` as an argument (rather than reading a global) lets tests create an
    app bound to the test database.
    """
    settings = settings or get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.state.settings = settings
    return app


app = create_app()
