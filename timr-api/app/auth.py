"""Auth primitives per SPEC.md section 2:

- HS256 JWTs signed with the `API_SECRET` env var, claims: sub, jti, iat.
  No `exp` claim -- tokens are permanent until revoked.
- A token is valid iff:
    1. signature verifies against the *current* API_SECRET (rotating the
       secret is a global kill switch for every previously issued token),
    2. `sessions.revoked_at IS NULL` for the token's `jti`, and
    3. `iat >= users.tokens_valid_after`.
"""
import os
import time
import uuid
from typing import Optional

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.db import get_db

ALGORITHM = "HS256"

_ph = PasswordHasher()

bearer_scheme = HTTPBearer(auto_error=False)


def get_api_secret() -> str:
    secret = os.environ.get("API_SECRET")
    if not secret:
        raise RuntimeError(
            "API_SECRET environment variable must be set to run timr-api"
        )
    return secret


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def create_token(
    user_id: int,
    jti: Optional[str] = None,
    iat: Optional[int] = None,
    secret: Optional[str] = None,
) -> tuple[str, str, int]:
    """Issue a brand-new (token, jti, iat) tuple. No `exp` claim by design."""
    jti = jti or str(uuid.uuid4())
    iat = iat if iat is not None else int(time.time())
    secret = secret or get_api_secret()
    payload = {"sub": str(user_id), "jti": jti, "iat": iat}
    token = jwt.encode(payload, secret, algorithm=ALGORITHM)
    return token, jti, iat


def decode_token(token: str, secret: Optional[str] = None) -> dict:
    """Verify signature and return claims. Raises jose.JWTError on a bad
    signature (e.g. token signed with an old/rotated API_SECRET)."""
    secret = secret or get_api_secret()
    return jwt.decode(
        token,
        secret,
        algorithms=[ALGORITHM],
        options={"verify_exp": False, "require_iat": True, "require_sub": True},
    )


def is_token_valid(payload: dict, conn) -> bool:
    """Given an already signature-verified payload, apply the remaining two
    validity checks: not revoked, and issued after the last revoke-all."""
    jti = payload.get("jti")
    sub = payload.get("sub")
    iat = payload.get("iat")
    if jti is None or sub is None or iat is None:
        return False
    session_row = conn.execute(
        "SELECT revoked_at FROM sessions WHERE jti = ?", (jti,)
    ).fetchone()
    if session_row is None or session_row["revoked_at"] is not None:
        return False
    user_row = conn.execute(
        "SELECT tokens_valid_after FROM users WHERE id = ?", (int(sub),)
    ).fetchone()
    if user_row is None:
        return False
    if iat < user_row["tokens_valid_after"]:
        return False
    return True


def get_current_payload(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db=Depends(get_db),
) -> dict:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="not authenticated"
        )
    try:
        payload = decode_token(credentials.credentials)
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid token"
        )
    if not is_token_valid(payload, db):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token revoked or superseded",
        )
    return payload


def get_current_user_id(payload: dict = Depends(get_current_payload)) -> int:
    return int(payload["sub"])
