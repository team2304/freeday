import math
import secrets
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import ratelimit
from app.common import get_now
from app.config import get_settings
from app.db import get_session
from app.demo import seed_demo
from app.models import User
from app.security import (
    TOKEN_LIFETIME,
    create_token,
    hash_password,
    read_token,
    verify_password,
)

COOKIE = "session"
DEMO_LIFETIME = timedelta(days=7)
DEMO_DAILY_TOTAL = 100

router = APIRouter(prefix="/auth", tags=["auth"])
DbSession = Annotated[Session, Depends(get_session)]


def not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("Password cannot be only spaces")
    return value


Email = Annotated[EmailStr, AfterValidator(str.lower)]


class Registration(BaseModel):
    email: Email
    password: Annotated[str, Field(min_length=10, max_length=128), AfterValidator(not_blank)]


class Login(BaseModel):
    email: Email
    password: Annotated[str, Field(max_length=128)]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    is_demo: bool
    can_extract: bool


def current_user(db: DbSession, session: Annotated[str | None, Cookie()] = None) -> User:
    """Dependency for every route that needs a logged-in user."""
    user_id = read_token(session) if session else None
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(401, "Not logged in.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def cookie_flags() -> dict:
    # JavaScript cannot read it (httponly); other sites' POSTs do not send it (lax).
    secure = get_settings().environment != "local"
    return {"httponly": True, "samesite": "lax", "secure": secure, "path": "/"}


def start_session(response: Response, user: User) -> None:
    max_age = int(TOKEN_LIFETIME.total_seconds())
    response.set_cookie(COOKIE, create_token(user.id), max_age=max_age, **cookie_flags())


@router.post("/register", status_code=201, response_model=UserOut)
def register(body: Registration, request: Request, response: Response, db: DbSession) -> User:
    ratelimit.check("5/hour", "register", ratelimit.client_address(request))
    user = User(email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.") from None
    start_session(response, user)
    return user


@router.post("/login", response_model=UserOut)
def login(body: Login, request: Request, response: Response, db: DbSession) -> User:
    ratelimit.check("20/minute", "login-address", ratelimit.client_address(request))
    ratelimit.check("10/minute", "login-email", body.email)
    user = db.scalar(select(User).where(User.email == body.email))
    if not verify_password(body.password, user.password_hash if user else None):
        raise HTTPException(401, "Wrong email or password.")
    start_session(response, user)
    return user


def check_demo_total(db: Session, now: datetime) -> None:
    """At most DEMO_DAILY_TOTAL demo accounts in any 24 hours, for everyone together (D52).

    Counted in the database, not in memory: the free host restarts after every sleep.
    Requests at the same moment can go one or two over; acceptable for a cost guard.
    """
    since = now - timedelta(hours=24)
    count, oldest = db.execute(
        select(func.count(), func.min(User.created_at)).where(User.is_demo, User.created_at > since)
    ).one()
    if count >= DEMO_DAILY_TOTAL:
        wait = (oldest - since).total_seconds()
        raise HTTPException(
            429,
            "Too many demo accounts today. Please try again later.",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )


@router.post("/demo", status_code=201, response_model=UserOut)
def demo(
    request: Request,
    response: Response,
    db: DbSession,
    now: Annotated[datetime, Depends(get_now)],
) -> User:
    """A throwaway account with sample data, so visitors can look around without signing up."""
    ratelimit.check("10/hour", "demo", ratelimit.client_address(request))
    # Nobody knows this password, so the account can only be entered through this route.
    # Hashed before any database work: waiting for an argon2 slot must not hold a connection.
    password_hash = hash_password(secrets.token_urlsafe(32))
    check_demo_total(db, now)
    # No scheduler (D13): old demo accounts are removed when a new one is made (D43).
    # The database cascades the delete to their rules, shipments and containers.
    db.execute(delete(User).where(User.is_demo, User.created_at < now - DEMO_LIFETIME))
    user = User(
        email=f"demo-{secrets.token_hex(8)}@demo.invalid",
        password_hash=password_hash,
        is_demo=True,
    )
    db.add(user)
    db.flush()
    seed_demo(db, user, now.date())
    db.commit()
    start_session(response, user)
    return user


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE, **cookie_flags())


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user


class Invite(BaseModel):
    code: Annotated[str, Field(min_length=1, max_length=100)]


def is_invite_code(code: str) -> bool:
    """Constant-time comparison with every configured code, so timing reveals nothing."""
    given = code.encode()
    matched = False
    for valid in get_settings().invite_codes:
        matched |= secrets.compare_digest(given, valid.encode())
    return matched


@router.post("/invite", response_model=UserOut)
def redeem_invite(body: Invite, request: Request, user: CurrentUser, db: DbSession) -> User:
    """An invite code turns on live extraction for this account (D54)."""
    if user.is_demo:
        raise HTTPException(403, "Demo accounts cannot use invite codes. Create an account first.")
    ratelimit.check("5/hour", "invite", ratelimit.client_address(request))
    if not is_invite_code(body.code):
        raise HTTPException(400, "That invite code is not valid.")
    user.can_extract = True
    db.commit()
    return user
