"""The fields an extraction may return (D58). Every one may be null: a missing value stays
missing, never guessed. Lengths are checked here because providers ignore them (D57)."""

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.fields import clean_text

MAX_CONTAINERS = 20


def _optional_text(value: object) -> object:
    """Trim and collapse spaces, refuse control characters; an empty string means null."""
    value = clean_text(value)
    return None if value == "" else value


def Text(max_length: int):  # noqa: N802 (reads like a type in the models below)
    return Annotated[
        Annotated[str, Field(max_length=max_length)] | None, BeforeValidator(_optional_text)
    ]


class Fields(BaseModel):
    # Unknown keys are dropped: they cannot do anything, and refusing them would fail a job
    # for no reason. Nothing is coerced: a number where text belongs is an invalid reply.
    model_config = ConfigDict(extra="ignore")


class ExtractedContainer(Fields):
    number: Text(20) = None  # as printed, spaces and all; normalised when checked (D50)
    iso_type: Text(10) = None


class ExtractedFields(Fields):
    bl_number: Text(35) = None
    carrier: Text(80) = None
    vessel: Text(80) = None
    voyage: Text(20) = None
    pol_code: Text(10) = None
    pod_code: Text(10) = None
    containers: Annotated[list[ExtractedContainer], Field(max_length=MAX_CONTAINERS)] | None = None
