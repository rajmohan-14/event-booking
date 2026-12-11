"""Liveness and readiness endpoints, used by Docker health checks and deployment platforms."""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def liveness() -> dict[str, str]:
    """The process is running. Deliberately does not touch the database."""
    return {"status": "ok"}


@router.get(
    "/ready",
    response_model=None,
    responses={
        503: {
            "description": "The database is unreachable",
            "content": {
                "application/json": {
                    "example": {"status": "unavailable", "checks": {"database": "unavailable"}}
                }
            },
        }
    },
)
def readiness(request: Request) -> JSONResponse:
    """The instance can serve traffic: its database is reachable."""
    engine: Engine = request.app.state.engine
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.warning("Readiness check failed: database unreachable", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "checks": {"database": "unavailable"}},
        )
    return JSONResponse(content={"status": "ok", "checks": {"database": "ok"}})
