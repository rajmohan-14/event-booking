"""Authentication endpoints."""

from fastapi import APIRouter, status

from app.api.deps import AuthServiceDep
from app.schemas.auth import AuthResponse, RegisterRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, auth: AuthServiceDep) -> AuthResponse:
    """Create a customer account and return an access token for it."""
    result = auth.register(
        email=payload.email, password=payload.password, full_name=payload.full_name
    )
    return AuthResponse.of(result)
