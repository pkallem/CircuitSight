"""Accounts and sessions, plus the limits on how much AI work an account can ask for."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import time
import uuid

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from . import deps

COOKIE, LIFETIME = "cs_session", 30 * 86400
router = APIRouter(prefix="/api/auth")


def guard(x_circuitsight: str | None = Header(None)) -> None:
    # A custom header forces a CORS preflight, so other websites cannot act as a signed-in person.
    if x_circuitsight is None:
        raise HTTPException(403, "missing X-CircuitSight header")


def _hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"{salt.hex()}${digest.hex()}"


def _matches(password: str, stored: str) -> bool:
    return hmac.compare_digest(_hash(password, bytes.fromhex(stored.split("$")[0])), stored)


def _token_key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _recent(kind: str, who: str, seconds: float) -> int:
    row = deps.bench().db.one("SELECT COUNT(*) AS n FROM events WHERE kind=? AND who=? AND at>?",
                              (kind, who, time.time() - seconds))
    return row["n"]


def _record(kind: str, who: str) -> None:
    deps.bench().db.write("INSERT INTO events VALUES (?,?,?)", (kind, who, time.time()))


def _address(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "") if os.environ.get("VERCEL") else ""
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


def current_user(cs_session: str | None = Cookie(None)) -> dict:
    user = cs_session and deps.bench().db.one(
        "SELECT u.id, u.email, u.name FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token=? AND s.expires>?",
        (_token_key(cs_session), time.time()))
    if not user:
        raise HTTPException(401, "please sign in")
    return user


def allow_ai(user: dict) -> None:
    """Every AI request costs money, so each account and the whole site have a daily ceiling."""
    per_user = int(os.environ.get("CIRCUITSIGHT_DAILY_LIMIT", 20))
    total = int(os.environ.get("CIRCUITSIGHT_DAILY_TOTAL", 100))
    with deps.bench().lock:
        if _recent("ai", user["id"], 86400) >= per_user:
            raise HTTPException(429, f"You have used today's {per_user} CircuitSight requests. Try again tomorrow.")
        row = deps.bench().db.one("SELECT COUNT(*) AS n FROM events WHERE kind='ai' AND at>?", (time.time() - 86400,))
        if row["n"] >= total:
            raise HTTPException(429, "CircuitSight has reached its limit for today. Try again tomorrow.")
        _record("ai", user["id"])


def _start(response: Response, request: Request, user: dict) -> dict:
    token = secrets.token_urlsafe(32)
    store = deps.bench()
    store.db.write("DELETE FROM sessions WHERE expires<?", (time.time(),))
    store.db.write("INSERT INTO sessions VALUES (?,?,?)", (_token_key(token), user["id"], time.time() + LIFETIME))
    secure = request.url.scheme == "https" or bool(os.environ.get("VERCEL"))
    response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True, samesite="lax", secure=secure, path="/")
    return {"id": user["id"], "email": user["email"], "name": user["name"]}


class Credentials(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)
    name: str = Field("", max_length=80)
    invite: str = Field("", max_length=100)


def _signups() -> str:
    return "closed" if os.environ.get("CIRCUITSIGHT_SIGNUPS") == "off" else \
        "invite" if os.environ.get("CIRCUITSIGHT_INVITE_CODE") else "open"


@router.get("/config")
def config() -> dict:
    return {"signups": _signups()}


@router.post("/signup", dependencies=[Depends(guard)])
def signup(body: Credentials, request: Request, response: Response) -> dict:
    email = body.email.strip().lower()
    if _signups() == "closed":
        raise HTTPException(403, "New accounts are closed.")
    if _signups() == "invite" and not hmac.compare_digest(body.invite.encode(), os.environ["CIRCUITSIGHT_INVITE_CODE"].encode()):
        raise HTTPException(403, "That invite code is not right.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Enter an email address.")
    if len(body.password) < 10:
        raise HTTPException(422, "Use a password of at least 10 characters.")
    address = _address(request)
    if _recent("signup", address, 3600) >= 5:
        raise HTTPException(429, "Too many new accounts from here. Try again later.")
    store = deps.bench()
    with store.lock:
        if store.db.one("SELECT id FROM users WHERE email=?", (email,)):
            raise HTTPException(409, "There is already an account with that email.")
        first = store.db.one("SELECT COUNT(*) AS n FROM users")["n"] == 0
        user = {"id": uuid.uuid4().hex, "email": email, "name": body.name.strip() or email.split("@")[0]}
        store.db.write("INSERT INTO users VALUES (?,?,?,?,?)",
                       (user["id"], email, user["name"], _hash(body.password), time.time()))
    _record("signup", address)
    if first and not store.db.postgres:  # projects made before accounts existed, on this machine
        store.claim_unowned(user["id"])
    return _start(response, request, user)


@router.post("/login", dependencies=[Depends(guard)])
def login(body: Credentials, request: Request, response: Response) -> dict:
    email = body.email.strip().lower()
    key = f"{email}|{_address(request)}"
    if _recent("login-failed", key, 900) >= 8:
        raise HTTPException(429, "Too many attempts. Wait a few minutes.")
    user = deps.bench().db.one("SELECT * FROM users WHERE email=?", (email,))
    if not _matches(body.password, user["password"] if user else "00$00") or not user:
        _record("login-failed", key)
        raise HTTPException(401, "Wrong email or password.")
    return _start(response, request, user)


@router.post("/logout", dependencies=[Depends(guard)])
def logout(response: Response, cs_session: str | None = Cookie(None)) -> dict:
    if cs_session:
        deps.bench().db.write("DELETE FROM sessions WHERE token=?", (_token_key(cs_session),))
    response.delete_cookie(COOKIE, path="/")
    return {}


@router.get("/me")
def me(user: dict = Depends(current_user)) -> dict:
    return user
