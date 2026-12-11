import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.db import db_session
from backend.deployment import synthetic_mode
from backend.models import Account, LoginLimit, LoginSession

Db = Annotated[Session, Depends(db_session)]
SESSION_AGE = timedelta(hours=8)


def _password_key(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024**2)


def hash_password(password: str) -> str:
    if not 12 <= len(password) <= 128:
        raise ValueError("Password must contain 12–128 characters")
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_password_key(password, salt).hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    salt, digest = map(bytes.fromhex, stored.split(":")) if stored else (bytes(16), bytes(64))
    matches = hmac.compare_digest(_password_key(password, salt), digest)
    return stored is not None and matches


def allow_login(db: Session, account: Account) -> bool:
    old_window = LoginLimit.expires_at <= func.now()
    statement = insert(LoginLimit).values(
        account_id=account.id, attempts=1, expires_at=func.now() + timedelta(minutes=15),
    )
    attempts = db.scalar(statement.on_conflict_do_update(
        index_elements=[LoginLimit.account_id],
        set_={
            "attempts": case((old_window, 1), else_=func.least(LoginLimit.attempts + 1, 9)),
            "expires_at": case((old_window, statement.excluded.expires_at), else_=LoginLimit.expires_at),
        },
    ).returning(LoginLimit.attempts))
    # Persist even if the credentials fail or the request is interrupted.
    db.commit()
    return attempts <= 8


def lock_account(db: Session, account_id: UUID) -> None:
    key = int.from_bytes(account_id.bytes[:8], "big", signed=True)
    db.execute(select(func.pg_advisory_xact_lock(key)))


def trusted_origin() -> str:
    value = os.environ.get("OPSPILOT_ORIGIN", "http://127.0.0.1:5173")
    parts = urlsplit(value)
    if (
        not parts.hostname or parts.username or parts.password or parts.path or parts.query or parts.fragment
        or parts.scheme not in {"http", "https"}
        or value != f"{parts.scheme}://{parts.netloc}"
    ):
        raise ValueError("OPSPILOT_ORIGIN must be a canonical HTTP or HTTPS origin")
    if parts.hostname not in {"localhost", "127.0.0.1", "::1"} and not (
        synthetic_mode() and parts.scheme == "https" and os.environ.get("OPSPILOT_ALLOW_PUBLIC_DEMO") == "1"
    ):
        raise ValueError("A non-loopback origin requires explicitly authorized synthetic-demo HTTPS mode")
    return value


def require_origin(request: Request) -> None:
    if request.headers.get("origin") != trusted_origin():
        raise HTTPException(status_code=403, detail="Origin is not allowed")


def _cookie() -> tuple[str, bool]:
    secure = trusted_origin().startswith("https://")
    return ("__Host-opspilot" if secure else "opspilot"), secure


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def set_session(db: Session, account: Account, request: Request, response: Response) -> None:
    name, secure = _cookie()
    previous = request.cookies.get(name)
    if previous and (record := db.get(LoginSession, token_digest(previous))):
        db.delete(record)
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(
        token_hash=token_digest(token),
        account_id=account.id,
        expires_at=datetime.now(UTC) + SESSION_AGE,
    ))
    db.execute(delete(LoginLimit).where(LoginLimit.account_id == account.id))
    db.commit()
    response.set_cookie(
        name, token, max_age=int(SESSION_AGE.total_seconds()),
        secure=secure, httponly=True, samesite="strict", path="/",
    )


def clear_session(db: Session, request: Request, response: Response) -> None:
    name, secure = _cookie()
    token = request.cookies.get(name)
    if token and (record := db.get(LoginSession, token_digest(token))):
        db.delete(record)
        db.commit()
    response.delete_cookie(name, path="/", secure=secure, httponly=True, samesite="strict")


def require_account(db: Db, request: Request) -> Account:
    name, _ = _cookie()
    token = request.cookies.get(name)
    if token:
        account = db.scalar(
            select(Account)
            .join(LoginSession, Account.id == LoginSession.account_id)
            .where(
                LoginSession.token_hash == token_digest(token),
                LoginSession.expires_at > datetime.now(UTC),
                Account.enabled.is_(True),
            )
        )
        if account:
            return account
    raise HTTPException(status_code=401, detail="Sign in required")


Actor = Annotated[Account, Depends(require_account)]


def roles(*allowed: str):
    def check(account: Actor) -> Account:
        if account.role not in allowed:
            raise HTTPException(status_code=403, detail="Role is not allowed")
        return account

    return check
