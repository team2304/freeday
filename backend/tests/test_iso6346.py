import pytest

from app.iso6346 import is_container_number


@pytest.mark.parametrize(
    "number",
    [
        "CSQU3054383",  # the worked example in the standard
        "MSCU6639870",
        "TGHU1234588",
        "ABCJ1234563",
        "ABCZ0000010",
    ],
)
def test_valid_numbers(number):
    assert is_container_number(number)


@pytest.mark.parametrize(
    "number",
    [
        "CSQU3054384",  # wrong check digit
        "CSQA3054383",  # the fourth letter must be U, J or Z
        "CSQU305438",  # too short
        "CSQU30543833",  # too long
        "CS1U3054383",  # digit among the owner letters
        "CSQU30543A3",
        "csqu3054383",  # callers upper-case first
        " CSQU3054383",
        "CSQU３０５４３８３",  # full-width digits
        "",
    ],
)
def test_invalid_numbers(number):
    assert not is_container_number(number)


def test_a_check_value_of_ten_is_written_as_zero():
    assert sum(is_container_number(f"ABCU000000{digit}") for digit in range(10)) == 1
