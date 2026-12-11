"""Normalised input types, shared so that shipments, containers and rules match exactly."""

from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field

from app.iso6346 import is_container_number


def clean_text(value: object) -> object:
    """Trim and collapse spaces. Rejects control characters, which Postgres or UTF-8 refuse."""
    if not isinstance(value, str):
        return value
    value = " ".join(value.split())
    if not value.isprintable():
        raise ValueError("Contains characters that are not allowed")
    return value


def _code(value: object) -> object:
    value = clean_text(value)
    return value.upper() if isinstance(value, str) else value


def normalize_container_number(value: str) -> str:
    """As printed on a box or a B/L ("CSQU 305438-3") to the stored form ("CSQU3054383") (D50).

    Only spaces and hyphens are dropped; anything else stays, so the checks still reject it.
    Used for typed numbers and, from M3, for extracted ones.
    """
    return "".join(value.split()).replace("-", "").upper()


def _container_number(value: object) -> object:
    value = clean_text(value)
    return normalize_container_number(value) if isinstance(value, str) else value


def _check_container_number(value: str) -> str:
    if not is_container_number(value):
        raise ValueError("Not a valid ISO 6346 container number: check the letters and digits")
    return value


def text(max_length: int):
    return Annotated[str, Field(min_length=1, max_length=max_length), BeforeValidator(clean_text)]


def code(max_length: int, pattern: str | None = None):
    constraints = Field(min_length=1, max_length=max_length, pattern=pattern)
    return Annotated[str, constraints, BeforeValidator(_code)]


Carrier = code(80)
BlNumber = code(35)
PortCode = code(5, r"^[A-Z0-9]{5}$")
EquipmentType = code(4, r"^[A-Z0-9]{4}$")
ContainerNumber = Annotated[
    str,
    Field(min_length=1, max_length=11),
    BeforeValidator(_container_number),
    AfterValidator(_check_container_number),
]
Incoterm = code(3, r"^[A-Z]{3}$")
Currency = code(3, r"^[A-Z]{3}$")
# A sane range also keeps date arithmetic from overflowing.
Day = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2100, 12, 31))]
FreeDays = Annotated[int, Field(ge=0, le=365, strict=True)]
