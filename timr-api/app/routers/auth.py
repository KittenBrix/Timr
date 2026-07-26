import time

from fastapi import APIRouter, Depends, HTTPException, status

from app import auth as auth_mod
from app.db import get_db
from app.schemas import (
    LoginRequest,
    LoginResponse,
    MeOut,
    RegisterRequest,
    RegisterResponse,
    SessionOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db=Depends(get_db)):
    existing = db.execute(
        "SELECT id FROM users WHERE username = ?", (body.username,)
    ).fetchone()
    if existing is not None:
        raise HTTPException(status_code=409, detail="username already taken")
    password_hash = auth_mod.hash_password(body.password)
    now = int(time.time())
    cur = db.execute(
        "INSERT INTO users (username, password_hash, tokens_valid_after, created_at) "
        "VALUES (?, ?, 0, ?)",
        (body.username, password_hash, now),
    )
    db.commit()
    return {"user_id": cur.lastrowid}


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, db=Depends(get_db)):
    user = db.execute(
        "SELECT * FROM users WHERE username = ?", (body.username,)
    ).fetchone()
    if user is None or not auth_mod.verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="invalid username or password")
    token, jti, iat = auth_mod.create_token(user["id"])
    db.execute(
        "INSERT INTO sessions (jti, user_id, device_name, created_at, revoked_at) "
        "VALUES (?, ?, ?, ?, NULL)",
        (jti, user["id"], body.device_name, iat),
    )
    db.commit()
    return {"token": token, "jti": jti}


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    payload: dict = Depends(auth_mod.get_current_payload), db=Depends(get_db)
):
    user_id = int(payload["sub"])
    current_jti = payload["jti"]
    rows = db.execute(
        "SELECT jti, device_name, created_at FROM sessions "
        "WHERE user_id = ? AND revoked_at IS NULL ORDER BY created_at DESC",
        (user_id,),
    ).fetchall()
    return [
        {
            "jti": r["jti"],
            "device_name": r["device_name"],
            "created_at": r["created_at"],
            "is_current": r["jti"] == current_jti,
        }
        for r in rows
    ]


@router.delete("/sessions/{jti}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    jti: str, user_id: int = Depends(auth_mod.get_current_user_id), db=Depends(get_db)
):
    row = db.execute("SELECT user_id FROM sessions WHERE jti = ?", (jti,)).fetchone()
    if row is None or row["user_id"] != user_id:
        raise HTTPException(status_code=404, detail="session not found")
    db.execute(
        "UPDATE sessions SET revoked_at = ? WHERE jti = ?", (int(time.time()), jti)
    )
    db.commit()
    return None


@router.post("/sessions/revoke-all", status_code=status.HTTP_204_NO_CONTENT)
def revoke_all(
    user_id: int = Depends(auth_mod.get_current_user_id), db=Depends(get_db)
):
    now = int(time.time())
    db.execute("UPDATE users SET tokens_valid_after = ? WHERE id = ?", (now, user_id))
    db.commit()
    return None


@router.get("/me", response_model=MeOut)
def me(user_id: int = Depends(auth_mod.get_current_user_id), db=Depends(get_db)):
    row = db.execute(
        "SELECT id, username, created_at FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="user not found")
    return dict(row)
