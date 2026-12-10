"""Authentication endpoints."""

from fastapi import APIRouter, status

from app.api.deps import AuthServiceDep, CurrentUser
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, auth: AuthServiceDep) -> AuthResponse:
    """Create a customer account and return an access token for it."""
    result = auth.register(
        email=payload.email, password=payload.password, full_name=payload.full_name
    )
    return AuthResponse.of(result)


@router.post("/login")
def login(payload: LoginRequest, auth: AuthServiceDep) -> AuthResponse:
    """Exchange email and password for an access token."""
    return AuthResponse.of(auth.login(email=payload.email, password=payload.password))


@router.get("/me")
def me(user: CurrentUser) -> UserResponse:
    """The signed-in user's profile."""
    return UserResponse.of(user)
