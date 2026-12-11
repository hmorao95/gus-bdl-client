"""Tests for the code helpers: TERYT codes, year arguments and attribute flags."""

from __future__ import annotations

import pytest

from gusbdl.codes import ATTRIBUTES, MISSING_ATTRIBUTES, parse_years, teryt_code


@pytest.mark.parametrize(
    ("unit_id", "expected"),
    [
        ("000000000000", None),  # Poland
        ("010000000000", None),  # macroregion
        ("011200000000", "12"),  # Małopolskie
        ("011210000000", None),  # a region
        ("011212000000", None),  # subregion krakowski
        ("011212001000", "1201"),  # powiat bocheński
        ("011212001011", "1201011"),  # Bochnia, urban gmina
        ("011212001011-0981682", None),  # a statistical locality
        ("abc", None),
    ],
)
def test_teryt_code(unit_id, expected):
    """The TERYT code follows the unit's level."""
    assert teryt_code(unit_id) == expected


@pytest.mark.parametrize(
    ("years", "expected"),
    [
        (None, None),
        (2024, [2024]),
        ("2024", [2024]),
        ("2024, 2020", [2020, 2024]),
        ("2015-2017", [2015, 2016, 2017]),
        ("2015:2016", [2015, 2016]),
        ([2021, "2020", 2021], [2020, 2021]),
    ],
)
def test_parse_years(years, expected):
    """Years come as a number, text, a range or an iterable."""
    assert parse_years(years) == expected


@pytest.mark.parametrize("bad", ["20", "2024-2020", ["x"], "2020;2021"])
def test_parse_years_rejects(bad):
    """Anything but four-digit years, or a backward range, is refused."""
    with pytest.raises(ValueError, match=r"(?i)year"):
        parse_years(bad)


def test_missing_attributes_are_known():
    """Every not-available flag is in the attribute table."""
    assert ATTRIBUTES.keys() >= MISSING_ATTRIBUTES
    assert ATTRIBUTES[4][0] == "x"
