"""This module holds one live smoke test of the real BDL API (opt in with ``-m live``)."""

from __future__ import annotations  # For postponed evaluation of annotations

import pytest  # For the live marker

from gusbdl import BDLClient  # For the client under test


@pytest.mark.live
def test_live_population_of_voivodeships():
    """This function checks that the live API gives the population of the 16 voivodeships in 2024 (1 page + measures, 2 requests)."""
    with BDLClient() as client:
        frame = client.data_by_variable(72305, unit_level=2, years=2024)
    assert len(frame) == 16
    assert frame["teryt"].str.len().eq(2).all()
    assert frame["unit"].iloc[0] == "person"
    assert frame["value"].sum() > 37_000_000
