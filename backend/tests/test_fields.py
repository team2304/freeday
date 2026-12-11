"""Shared input normalisers (D50): the same rules for typed and, from M3, extracted values."""

import pytest

from app.fields import normalize_container_number


@pytest.mark.parametrize(
    "typed, stored",
    [
        ("CSQU3054383", "CSQU3054383"),
        ("csqu3054383", "CSQU3054383"),
        ("CSQU 305438 3", "CSQU3054383"),
        ("CSQU 305438-3", "CSQU3054383"),
        ("csqu-305438-3", "CSQU3054383"),
        ("  CSQU  305438\t3 ", "CSQU3054383"),
        ("TGHU 123456 7", "TGHU1234567"),
    ],
)
def test_spaces_and_hyphens_are_dropped_and_letters_upper_cased(typed, stored):
    assert normalize_container_number(typed) == stored


def test_other_characters_are_kept_for_the_checks_to_reject():
    assert normalize_container_number("CSQU.305438/3") == "CSQU.305438/3"
