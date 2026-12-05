"""Authentication REST endpoints (login & session status check)."""

from typing import Optional

from fastapi import APIRouter, Header, HTTPException, status

from backend.app.auth import (
    create_access_token,
    extract_bearer_user,
    has_credentials_configured,
    is_auth_configured,
    verify_user_credentials,
)
from backend.app.schemas import AuthStatusResponse, LoginRequest, LoginResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/status", response_model=AuthStatusResponse)
def get_auth_status(authorization: Optional[str] = Header(default=None)) -> AuthStatusResponse:
    user = extract_bearer_user(authorization)
    return AuthStatusResponse(
        auth_enabled=is_auth_configured(),
        authenticated=user is not None,
        username=user,
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest) -> LoginResponse:
    if not has_credentials_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Server login password is not configured (set AUTH_PASSWORD in .env or Railway).",
        )
    if not verify_user_credentials(payload.username, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    clean_user = payload.username.strip()
    token, exp = create_access_token(clean_user)
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        username=clean_user,
        expires_at=exp,
    )
