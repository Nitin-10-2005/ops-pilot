from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from backend.models import Account
from backend.security import (
    Actor, Db, allow_login, clear_session, lock_account, require_origin, set_session, verify_password,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128, repr=False)


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    role: Literal["analyst", "manager"]


@router.post("/login", dependencies=[Depends(require_origin)], response_model=Profile)
def login(credentials: Credentials, db: Db, request: Request, response: Response):
    account = db.scalar(select(Account).where(Account.email == credentials.email.strip().lower()))
    if account and not allow_login(db, account):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if account:
        lock_account(db, account.id)
        db.refresh(account)
    if not verify_password(credentials.password, account.password_hash if account else None):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not account.enabled:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    response.headers["Cache-Control"] = "no-store"
    set_session(db, account, request, response)
    return account


@router.get("/me", response_model=Profile)
def me(account: Actor, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return account


@router.post("/logout", status_code=204, dependencies=[Depends(require_origin)])
def logout(db: Db, request: Request, response: Response) -> None:
    clear_session(db, request, response)
