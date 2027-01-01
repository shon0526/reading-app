import logging
import uuid
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWKClientError

from app.config import get_settings

ALGORITHMS = ["ES256", "RS256"]
SERVICE_UNAVAILABLE_MESSAGE = "サーバーに接続できません。時間をおいてもう一度お試しください"
_UNKNOWN_KID_ERROR = "Unable to find a signing key that matches"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    access_token: str = field(repr=False)


@lru_cache
def get_jwks_client() -> PyJWKClient:
    base_url = get_settings().supabase_url.rstrip("/")
    return PyJWKClient(f"{base_url}/auth/v1/.well-known/jwks.json", timeout=5)


def _unauthorized(detail: str = "認証情報が無効です") -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(
    cred: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
    jwks: Annotated[PyJWKClient, Depends(get_jwks_client)],
) -> CurrentUser:
    if cred is None:
        raise _unauthorized("認証が必要です")
    token = cred.credentials

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        raise _unauthorized() from None
    kid = header.get("kid")
    if header.get("alg") not in ALGORITHMS or not isinstance(kid, str) or not kid:
        raise _unauthorized()

    try:
        key = jwks.get_signing_key(kid)
    except Exception as e:
        if isinstance(e, PyJWKClientError) and str(e).startswith(_UNKNOWN_KID_ERROR):
            raise _unauthorized() from None
        logger.warning("公開鍵の取得に失敗しました: %s", type(e).__name__)
        raise HTTPException(503, SERVICE_UNAVAILABLE_MESSAGE) from None

    try:
        payload = jwt.decode(
            token,
            key,
            algorithms=ALGORITHMS,
            audience="authenticated",
            leeway=10,
            options={"require": ["exp", "sub"]},
        )
        user_id = str(uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, ValueError):
        raise _unauthorized() from None

    return CurrentUser(id=user_id, access_token=token)
