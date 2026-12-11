"""Deterministic checks on extracted fields (D58). They produce warnings for the person who
reviews the result, never errors: the human decides."""

import re
from collections.abc import Collection

from app.extraction.schema import ExtractedFields
from app.fields import normalize_container_number
from app.iso6346 import is_container_number

# UN/LOCODE: two letters for the country, three letters or digits for the place.
_LOCODE = re.compile(r"[A-Z]{2}[A-Z0-9]{3}")


def _warning(field: str, message: str) -> dict:
    return {"field": field, "message": message}


def validate(fields: ExtractedFields, known_port_codes: Collection[str]) -> list[dict]:
    warnings = []
    if fields.bl_number is None:
        warnings.append(_warning("bl_number", "B/L number missing."))
    if fields.carrier is None:
        warnings.append(_warning("carrier", "Carrier missing."))

    for name in ("pol_code", "pod_code"):
        code = getattr(fields, name)
        if code is None:
            continue
        if not _LOCODE.fullmatch(code.upper()):
            warnings.append(_warning(name, "Not a UN/LOCODE (5 characters, like INNSA)."))
        elif name == "pod_code" and code.upper() not in known_port_codes:
            # Only the discharge port decides which day "today" is (D3).
            message = "Port not in the list: today's date will be taken in UTC."
            warnings.append(_warning(name, message))

    if not fields.containers:
        warnings.append(_warning("containers", "No containers found."))
        return warnings
    seen = set()
    for index, container in enumerate(fields.containers):
        field = f"containers.{index}.number"
        if container.number is None:
            warnings.append(_warning(field, "Container number missing."))
            continue
        number = normalize_container_number(container.number)
        if not is_container_number(number):
            message = "Not a valid ISO 6346 container number: check the letters and digits."
            warnings.append(_warning(field, message))
        elif number in seen:
            warnings.append(_warning(field, "This container is listed twice."))
        seen.add(number)
    return warnings
