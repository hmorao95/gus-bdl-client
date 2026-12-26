"""This module tests the code helpers: TERYT codes, year arguments and attribute flags."""

from __future__ import annotations  # For postponed evaluation of annotations

import pytest  # For parametrize and raises

from gusbdl.codes import (
    ATTRIBUTES,  # For the attribute table
    MISSING_ATTRIBUTES,  # For the not-available flags
    parse_years,  # For the year parser
    teryt_code,  # For the TERYT helper
)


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
    """This function checks that the TERYT code follows the unit's level."""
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
    """This function checks that years come as a number, text, a range or an iterable."""
    assert parse_years(years) == expected


@pytest.mark.parametrize("bad", ["20", "2024-2020", ["x"], "2020;2021"])
def test_parse_years_rejects(bad):
    """This function checks that anything but four-digit years, or a backward range, is refused."""
    with pytest.raises(ValueError, match=r"(?i)year"):
        parse_years(bad)


@pytest.mark.parametrize("empty", [[], (), set(), range(0), "", " ", ","])
def test_parse_years_refuses_an_empty_selection(empty):
    """This function checks that no years at all is an error: only ``None`` means every year."""
    with pytest.raises(ValueError, match="at least one year"):
        parse_years(empty)


def test_missing_attributes_are_known():
    """This function checks that every not-available flag is in the attribute table."""
    assert ATTRIBUTES.keys() >= MISSING_ATTRIBUTES
    assert ATTRIBUTES[4][0] == "x"
