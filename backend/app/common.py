"""Small pieces every resource API uses."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def not_found() -> HTTPException:
    return HTTPException(404, "Not found.")


def check_id(value: int) -> None:
    """The columns are 32-bit; Postgres raises on a larger number instead of finding nothing."""
    if not 0 < value < 2**31:
        raise not_found()


def invalid(field: str, message: str) -> RequestValidationError:
    """For checks made in a route: same shape as other validation errors, so forms can show it."""
    return RequestValidationError([{"type": "value_error", "loc": ("body", field), "msg": message}])


def save(db: Session, duplicate_message: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, duplicate_message) from None


def get_now() -> datetime:
    """The clock as a dependency, so tests can fix it."""
    return datetime.now(UTC)


Now = Annotated[datetime, Depends(get_now)]
