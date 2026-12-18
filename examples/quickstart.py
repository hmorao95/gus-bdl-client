"""
This module is a runnable tour of gus-bdl-client (calls the live BDL API).

Run with ``uv run python examples/quickstart.py``. It sends about six requests,
one every 9 s without an API key (set ``GUS_BDL_CLIENT_ID`` for more).
"""

from __future__ import annotations  # For postponed evaluation of annotations

from gusbdl import BDLClient  # For the client the tour drives

POPULATION = 72305  # population, total (persons)
MALOPOLSKIE = "011200000000"

with BDLClient(lang="en") as client:
    # The top of the subject tree.
    print(client.subjects()[["id", "name"]])

    # Variables whose labels mention population, at voivodeship level.
    print(client.search_variables("population", level=2, years=2024).head())

    # The 16 voivodeships, with TERYT codes.
    print(client.units(level=2)[["id", "name", "teryt"]])

    # Population of each voivodeship, one column per year.
    print(
        client.data_by_variable(POPULATION, unit_level=2, years="2020-2024", wide=True)
    )

    # Population of the powiats of Małopolskie in 2024, tidy.
    print(
        client.data_by_variable(
            POPULATION, unit_level=5, unit_parent_id=MALOPOLSKIE, years=2024
        )
    )
