"""ISO 6346 container numbers: owner code, category letter, serial number and check digit."""

import re
from string import ascii_uppercase

_FORMAT = re.compile(r"[A-Z]{3}[UJZ][0-9]{7}")


def _letter_values() -> dict[str, int]:
    # A is 10 and the letters count upwards, skipping the multiples of 11.
    allowed = (value for value in range(10, 39) if value % 11)
    return dict(zip(ascii_uppercase, allowed, strict=True))


_VALUES = _letter_values() | {str(digit): digit for digit in range(10)}


def is_container_number(number: str) -> bool:
    """Expects the normalised form: upper case, no spaces."""
    if not _FORMAT.fullmatch(number):
        return False
    total = sum(_VALUES[character] * 2**position for position, character in enumerate(number[:10]))
    return total % 11 % 10 == int(number[10])
