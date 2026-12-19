import os
import json
import hmac
import time
import base64
import hashlib
import secrets
from typing import Optional
from fastapi import APIRouter, HTTPException, Request, Response, Depends
from pydantic import BaseModel

from backend.config import DATA_DIR
from backend.core import db

SECRET_FILE = os.path.join(DATA_DIR, ".jwt_secret")


def _get_jwt_secret() -> str:
    env = os.environ.get("JWT_SECRET")
    if env:
        return env
    if os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    sec = secrets.token_hex(32)
    with open(SECRET_FILE, "w", encoding="utf-8") as f:
        f.write(sec)
    return sec


JWT_SECRET = _get_jwt_secret()
COOKIE_NAME = "rtai_token"


def _b64_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64_decode(txt: str) -> bytes:
    pad = "=" * (-len(txt) % 4)
    return base64.urlsafe_b64decode(txt + pad)


def create_token(user: dict, ttl_seconds: int = 86400 * 7) -> str:
    header = _b64_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload = _b64_encode(
        json.dumps(
            {
                "sub": user["id"],
                "username": user["username"],
                "role": user["role"],
                "exp": int(time.time()) + ttl_seconds,
            }
        ).encode("utf-8")
    )
    msg = f"{header}.{payload}".encode("ascii")
    sig = _b64_encode(hmac.new(JWT_SECRET.encode("utf-8"), msg, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def decode_token(token: str) -> Optional[dict]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b, payload_b, sig_b = parts
        msg = f"{header_b}.{payload_b}".encode("ascii")
        expected = _b64_encode(hmac.new(JWT_SECRET.encode("utf-8"), msg, hashlib.sha256).digest())
        if not secrets.compare_digest(sig_b, expected):
            return None
        payload = json.loads(_b64_decode(payload_b).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def get_current_user(request: Request) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        auth_hdr = request.headers.get("Authorization", "")
        if auth_hdr.lower().startswith("bearer "):
            token = auth_hdr[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    user = db.get_user_by_id(int(payload["sub"]))
    if not user or not user.get("active"):
        raise HTTPException(status_code=401, detail="Account inactive or not found")
    return user


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return user


class LoginPayload(BaseModel):
    username: str
    password: str


class CreateUserPayload(BaseModel):
    username: str
    full_name: str = ""
    role: str = "viewer"
    password: str


class UpdateUserPayload(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    active: Optional[bool] = None
    password: Optional[str] = None


def create_auth_router():
    r = APIRouter(prefix="/api", tags=["auth"])

    @r.post("/auth/login")
    def login(payload: LoginPayload, response: Response):
        user = db.get_user_by_username(payload.username)
        if not user or not user.get("active") or not db.verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid username or password")
        db.touch_user_login(user["id"])
        safe_user = {k: user[k] for k in ("id", "username", "full_name", "role", "active", "created_at", "last_login")}
        token = create_token(safe_user)
        response.set_cookie(
            key=COOKIE_NAME,
            value=token,
            httponly=True,
            samesite="lax",
            max_age=86400 * 7,
            path="/",
        )
        return {"status": "ok", "user": safe_user, "token": token}

    @r.post("/auth/logout")
    def logout(response: Response):
        response.delete_cookie(key=COOKIE_NAME, path="/")
        return {"status": "ok"}

    @r.get("/auth/me")
    def me(user: dict = Depends(get_current_user)):
        return {"user": user}

    @r.get("/users")
    def list_all_users(_: dict = Depends(require_admin)):
        return {"users": db.list_users()}

    @r.post("/users")
    def add_user(payload: CreateUserPayload, _: dict = Depends(require_admin)):
        if payload.role not in ("admin", "operator", "viewer"):
            raise HTTPException(status_code=400, detail="Role must be admin, operator, or viewer")
        if len(payload.password) < 4:
            raise HTTPException(status_code=400, detail="Password must be at least 4 characters")
        if db.get_user_by_username(payload.username):
            raise HTTPException(status_code=409, detail="Username already exists")
        created = db.create_user(payload.username, payload.full_name, payload.role, payload.password)
        return {"status": "ok", "user": created}

    @r.put("/users/{user_id}")
    def edit_user(user_id: int, payload: UpdateUserPayload, _: dict = Depends(require_admin)):
        if payload.role is not None and payload.role not in ("admin", "operator", "viewer"):
            raise HTTPException(status_code=400, detail="Role must be admin, operator, or viewer")
        updated = db.update_user(
            user_id,
            full_name=payload.full_name,
            role=payload.role,
            active=payload.active,
            password=payload.password,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="User not found")
        return {"status": "ok", "user": updated}

    @r.delete("/users/{user_id}")
    def remove_user(user_id: int, admin_user: dict = Depends(require_admin)):
        if admin_user["id"] == user_id:
            raise HTTPException(status_code=400, detail="Cannot delete your own active admin account")
        if not db.delete_user(user_id):
            raise HTTPException(status_code=404, detail="User not found")
        return {"status": "ok"}

    return r
