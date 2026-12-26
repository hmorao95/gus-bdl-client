"""
This module provides pure helpers for the codes of the Statistics Poland (GUS) Local Data Bank (BDL).

No HTTP here: the BDL's attribute flags and territorial levels, the TERYT
code of a BDL territorial unit id, and the parsing of the ``years``
argument. :mod:`gusbdl.client` uses them to build requests and data frames.
"""

from __future__ import annotations  # For postponed evaluation of annotations

import re  # For the year argument patterns
from typing import TYPE_CHECKING, Any  # For type-only imports and untyped years

if TYPE_CHECKING:
    from collections.abc import Iterable  # For the iterable years type hint

#: The BDL's attribute flags (``attrId``): id to (symbol, description), as
#: the ``attributes`` request listed them on 2026-12-11 (descriptions shortened
#: and the "less then" typo fixed). ``attributes()``
#: fetches the current list.
ATTRIBUTES: dict[int, tuple[str, str]] = {
    0: ("", ""),
    1: ("", ""),
    3: ("k", "Aggregate may be incomplete"),
    4: (
        "x",
        "Data not available, classified (statistical confidentiality) or not meaningful",
    ),
    7: ("a", "Value less than the approved presentation format"),
    9: ("s", "Preliminary estimates"),
    11: ("M", "Methodological changes"),
    13: ("K", "Methodological changes, aggregate may be incomplete"),
    14: ("X", "Methodological changes, data not available or classified"),
    15: ("-", "No information: change of presentation level, units or variables"),
    17: ("A", "Methodological changes, value less than the presentation format"),
    20: ("v", "Low-precision data"),
    21: ("v", "Low-precision data"),
    50: ("n", "Data not available yet"),
    91: (
        "x",
        "Data not available, classified (statistical confidentiality) or not meaningful",
    ),
    94: ("z", "Significant zero: zero result of non-zero inputs"),
    97: ("p", "Including data for the powiat and the city with powiat status"),
    98: ("Z", "Methodological changes, significant zero"),
}

#: Attribute flags whose value is a placeholder, not a number: the data are
#: not available, classified or not yet published (``x``, ``X``, ``-``,
#: ``n``). Their ``val`` (usually 0) becomes NaN unless ``mask_missing=False``.
MISSING_ATTRIBUTES = frozenset({4, 14, 15, 50, 91})

#: The territorial levels (``level`` / ``unit-level``).
LEVELS = {
    0: "Poland",
    1: "Macroregion",
    2: "Voivodeship",
    3: "Region",
    4: "Subregion",
    5: "Powiat (county)",
    6: "Gmina (municipality)",
}

# A twelve-digit territorial unit id.
_UNIT_ID = re.compile(r"^\d{12}$")
# A year range such as "2015-2020" or "2015:2020".
_YEAR_RANGE = re.compile(r"^(\d{4})\s*[-:]\s*(\d{4})$")


def teryt_code(unit_id: str) -> str | None:
    """
    This function returns the TERYT code of a BDL territorial unit id.

    The 12-digit BDL id is the macroregion (2 digits), the voivodeship (2),
    the region (1), the subregion (2), the powiat (2), the gmina (2) and the
    gmina type (1). The voivodeship, powiat, gmina and type digits are the
    TERYT code: ``011200000000`` (Małopolskie) is ``12``, and
    ``011212001011`` (Bochnia, urban gmina) is ``1201011``.

    Args:
        unit_id: A BDL unit id.

    Returns:
        The 2-digit voivodeship, 4-digit powiat or 7-digit gmina code, or
        ``None`` for Poland, macroregions, regions, subregions and anything
        that is not a 12-digit id (statistical localities, for example).
    """
    text = str(unit_id).strip()
    if not _UNIT_ID.match(text):
        return None
    voivodeship, powiat, gmina = text[2:4], text[7:9], text[9:12]
    if voivodeship == "00":
        return None
    if text[4:] == "0" * 8:
        return voivodeship
    if powiat == "00":
        return None
    if gmina == "000":
        return voivodeship + powiat
    return voivodeship + powiat + gmina


def parse_years(years: int | str | Iterable[int] | None) -> list[int] | None:
    """
    This function turns the ``years`` argument into a sorted list of distinct years.

    Args:
        years: ``None``, one year (``2024`` or ``"2024"``), a comma-separated
            string (``"2020,2022"``), a range (``"2015-2020"``, both ends
            included) or an iterable of years.

    Returns:
        The years, or ``None`` when ``years`` is ``None``.

    Raises:
        ValueError: If a year is not a four-digit number, a range runs
            backwards, or no year is given (the API would answer an empty
            selection with every year).
    """
    if years is None:
        return None
    if isinstance(years, int):
        items: list[Any] = [years]
    elif isinstance(years, str):
        text = years.strip()
        if match := _YEAR_RANGE.match(text):
            low, high = int(match.group(1)), int(match.group(2))
            if low > high:
                msg = f"The year range {years!r} runs backwards."
                raise ValueError(msg)
            return list(range(low, high + 1))
        items = [p for p in text.split(",") if p.strip()]
    else:
        items = list(years)
    out: set[int] = set()
    for item in items:
        text = str(item).strip()
        if not re.fullmatch(r"\d{4}", text):
            msg = f"Years must be four-digit numbers, got {item!r}."
            raise ValueError(msg)
        out.add(int(text))
    if not out:
        msg = "Give at least one year, or leave years out (None) for every year."
        raise ValueError(msg)
    return sorted(out)
