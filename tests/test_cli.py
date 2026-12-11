"""Tests for the ``gus-bdl`` command line (python-fire), driven through ``main``."""

from __future__ import annotations

import io
import sys

import pandas as pd
import pytest
import responses

import gusbdl.cli as cli_module
from gusbdl.cli import _flatten, _unit_id, _years, cli, main
from tests.conftest import (
    KRAKOWSKI,
    POPULATION,
    add_measures,
    add_route,
    last_page,
    load,
    query,
)


def _csv(text):
    """Read CSV text the CLI printed, ids kept as text."""
    return pd.read_csv(io.StringIO(text), dtype=str)


def test_flatten_and_years():
    """Fire's tuples are unpacked; years become text."""
    assert _flatten((1, (2, 3), [4])) == ["1", "2", "3", "4"]
    assert _years(None) is None
    assert _years((2020, 2024)) == "2020,2024"
    assert _years(2024) == "2024"


def test_unit_id_keeps_leading_zero():
    """A unit id Fire read as a number gets its leading zero back."""
    assert _unit_id(11200000000) == "011200000000"
    assert _unit_id("011200000000") == "011200000000"


@responses.activate
def test_subjects(capsys):
    """``gus-bdl subjects`` prints CSV."""
    add_route("subjects", last_page(load("subjects_top_en")), params=query(page=0))
    out = main(["subjects"])
    assert _csv(out)["id"].tolist()[:2] == ["K15", "K43"]
    assert "PRICES" in capsys.readouterr().out


@responses.activate
def test_subject_tree_and_search():
    """``subject-tree`` and ``search-subjects``."""
    add_route(
        "subjects", "synthetic_subjects_k3", params=query([("parent-id", "K3")], page=0)
    )
    add_route(
        "subjects/search",
        "synthetic_subjects_g7",
        params=query([("name", "sex")], page=0),
    )
    out = main(["subject-tree", "--subject-id", "K3", "--max-depth", "1"])
    assert _csv(out)["id"].tolist() == ["G7", "G8"]
    assert "P2137" in main(["search-subjects", "sex"])


@responses.activate
def test_variables_commands():
    """``variables`` and ``search-variables`` with years."""
    page = last_page(load("variables_search_population_en"))
    add_route(
        "variables",
        page,
        params=query(
            [("subject-id", "P2137"), ("year", "2020"), ("year", "2024")], page=0
        ),
    )
    add_route(
        "variables/search",
        page,
        params=query([("name", "population"), ("level", "2")], page=0),
    )
    assert len(_csv(main(["variables", "P2137", "--years", "2020,2024"]))) == 3
    out = main(["search-variables", "population", "--level", "2"])
    assert "total net migration" in out


@responses.activate
def test_units_commands():
    """``units`` and ``search-units`` show TERYT codes."""
    add_route(
        "units",
        last_page(load("units_level2_en")),
        params=query([("level", "2")], page=0),
    )
    add_route(
        "units/search",
        "synthetic_units_search",
        params=query([("name", "Bochnia")], page=0),
    )
    assert _csv(main(["units", "--level", "2"]))["teryt"].tolist() == ["12", "24", "08"]
    assert "1201011" in main(["search-units", "Bochnia"])


@responses.activate
def test_dictionary_commands():
    """The dictionary commands print CSV."""
    add_route("levels", "levels", params=query())
    add_route("attributes", "attributes_en", params=query())
    add_measures()
    add_route("aggregates", "synthetic_aggregates", params=query())
    add_route("years", "synthetic_years", params=query())
    assert "Poziom Województw" in main(["levels"])
    assert "Preliminary estimates" in main(["attributes"])
    assert "person" in main(["measures"])
    assert "urban gminas" in main(["aggregates"])
    assert "2024" in main(["years"])


@responses.activate
def test_data_by_variable_command(tmp_path):
    """``data-by-variable`` prints tidy CSV, a wide pivot or writes a file."""
    params = query([("unit-level", "2"), ("year", "2024")], page=0)
    for _ in range(3):
        add_route(
            f"data/by-variable/{POPULATION}",
            last_page(load("data_by_variable_72305_level2_en")),
            params=params,
        )
    add_measures()
    out = main(
        [
            "--no-cache",
            "data-by-variable",
            str(POPULATION),
            "--unit-level",
            "2",
            "--years",
            "2024",
        ]
    )
    frame = _csv(out)
    assert frame.loc[0, "teryt"] == "12"
    assert frame.loc[0, "date"] == "2023-01-01"

    wide = _csv(
        main(
            [
                "data-by-variable",
                str(POPULATION),
                "--unit-level",
                "2",
                "--years",
                "2024",
                "--wide",
            ]
        )
    )
    assert wide.columns.tolist() == ["unit_id", "unit_name", "teryt", "2023", "2024"]

    target = tmp_path / "pop.parquet"
    message = main(
        [
            "data-by-variable",
            str(POPULATION),
            "--unit-level",
            "2",
            "--years",
            "2024",
            "--output",
            str(target),
        ]
    )
    assert message == f"Wrote 6 rows to {target}"
    assert len(pd.read_parquet(target)) == 6


@responses.activate
def test_data_by_unit_command():
    """``data-by-unit`` takes the unit id and several variable ids."""
    add_route(
        f"data/by-unit/{KRAKOWSKI}",
        "data_by_unit_011212000000_en",
        params=query(
            [
                ("var-id", "72305"),
                ("var-id", "60559"),
                ("year", "2023"),
                ("year", "2024"),
            ],
            page=0,
        ),
    )
    add_measures()
    out = main(
        [
            "data-by-unit",
            KRAKOWSKI,
            "72305",
            "60559",
            "--years",
            "2023-2024",
            "--keep-missing",
        ]
    )
    assert len(_csv(out)) == 4


@responses.activate
def test_expected_error_exits_1(capsys):
    """An API error prints one line and exits 1."""
    add_route(f"variables/{POPULATION}", "error_not_found", status=404)
    add_route("subjects/search", "error_not_found", status=404)
    with pytest.raises(SystemExit) as info:
        main(["search-subjects", "nope"])
    assert info.value.code == 1
    assert "Error: BDL request" in capsys.readouterr().err


def test_bad_years_exit_1(capsys):
    """A malformed ``--years`` is an expected error."""
    with pytest.raises(SystemExit):
        main(["data-by-variable", "1", "--years", "20x4"])
    assert "Error: Years must be" in capsys.readouterr().err


def test_cli_returns_none(monkeypatch):
    """The console-script entry point returns None (exit status 0)."""
    calls = []
    monkeypatch.setattr(cli_module, "main", lambda: calls.append(1) or "text")
    assert cli() is None
    assert calls == [1]


def test_utf8_pipes(monkeypatch):
    """Redirected streams are switched to UTF-8; a console is left alone."""
    piped = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "__stdout__", piped)
    monkeypatch.setattr(sys, "__stderr__", None)
    cli_module._utf8_pipes()
    assert piped.encoding == "utf-8"


def test_module_entry_point_runs_cli():
    """``python -m gusbdl`` runs the same ``cli`` as the console script."""
    import gusbdl.__main__ as module_main

    assert module_main.cli is cli
