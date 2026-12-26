"""This module tests the ``gus-bdl`` command line (python-fire), driven through ``main``."""

from __future__ import annotations  # For postponed evaluation of annotations

import io  # For in-memory text and byte streams
import os  # For the system's line ending
import sys  # For swapping the standard streams

import pandas as pd  # For reading CSV and Parquet output
import pytest  # For raises
import responses  # For mocking the BDL API

import gusbdl.cli as cli_module  # For the UTF-8 pipes helper
from gusbdl.cli import (
    _flatten,  # For flattening Fire's values
    _unit_id,  # For unit ids
    _years,  # For the years flag
    cli,  # For the console entry point
    main,  # For running commands
)
from tests.conftest import (
    KRAKOWSKI,  # For the Krakowski unit id
    POPULATION,  # For the population variable id
    add_measures,  # For registering the measures answer
    add_route,  # For registering mocked answers
    last_page,  # For trimming paged answers
    load,  # For loading recorded answers
    query,  # For the exact query of a request
)


def _csv(text):
    """This function reads CSV text the CLI printed, ids kept as text."""
    return pd.read_csv(io.StringIO(text), dtype=str)


def test_flatten_and_years():
    """This function checks that Fire's tuples are unpacked; years become text."""
    assert _flatten((1, (2, 3), [4])) == ["1", "2", "3", "4"]
    assert _years(None) is None
    assert _years((2020, 2024)) == "2020,2024"
    assert _years(2024) == "2024"


def test_unit_id_keeps_leading_zero():
    """This function checks that a unit id Fire read as a number gets its leading zero back."""
    assert _unit_id(11200000000) == "011200000000"
    assert _unit_id("011200000000") == "011200000000"


@responses.activate
def test_subjects(capsys):
    """This function checks that ``gus-bdl subjects`` prints CSV."""
    add_route("subjects", last_page(load("subjects_top_en")), params=query(page=0))
    out = main(["subjects"])
    assert _csv(out)["id"].tolist()[:2] == ["K15", "K43"]
    assert "PRICES" in capsys.readouterr().out


@responses.activate
def test_subject_tree_and_search():
    """This function checks that ``subject-tree`` and ``search-subjects`` work."""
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
    """This function checks that ``variables`` and ``search-variables`` work with years."""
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
    """This function checks that ``units`` and ``search-units`` show TERYT codes."""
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
@pytest.mark.parametrize("text", ["births,deaths", "births, deaths", "2024", "1.10"])
@pytest.mark.parametrize(
    ("command", "path", "answer"),
    [
        ("search-subjects", "subjects/search", "synthetic_subjects_g7"),
        ("search-variables", "variables/search", "variables_search_population_en"),
        ("search-units", "units/search", "synthetic_units_search"),
    ],
)
def test_search_text_is_sent_as_typed(command, path, answer, text):
    """This function checks that a search text with a comma, or a number, is not read as a Python value."""
    add_route(path, last_page(load(answer)), params=query([("name", text)], page=0))
    assert len(_csv(main([command, text]))) > 0


@responses.activate
def test_parent_unit_of_zeros_is_sent_whole():
    """This function checks that Poland's id, twelve zeros, reaches the API as it is."""
    poland = "0" * 12
    page = last_page(load("units_level2_en"))
    add_route("units", page, params=query([("parent-id", poland)], page=0))
    assert len(_csv(main(["units", "--parent-id", poland]))) == 3


@responses.activate
def test_dictionary_commands():
    """This function checks that the dictionary commands print CSV."""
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
    """This function checks that ``data-by-variable`` prints tidy CSV, a wide pivot or writes a file."""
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
    """This function checks that ``data-by-unit`` takes the unit id and several variable ids."""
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
@pytest.mark.parametrize(
    "command", [["levels"], ["data-by-variable", str(POPULATION), "--unit-level", "2"]]
)
def test_redirected_csv_has_no_blank_lines(command, monkeypatch):
    """This function checks that CSV sent to a file on Windows has one line per row."""
    add_route("levels", "levels", params=query())
    add_route(
        f"data/by-variable/{POPULATION}",
        last_page(load("data_by_variable_72305_level2_en")),
        params=query([("unit-level", "2")], page=0),
    )
    add_measures()
    # A redirected stdout on Windows: text mode, "\n" written as "\r\n".
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, "utf-8", newline="\r\n", write_through=True)
    monkeypatch.setattr(os, "linesep", "\r\n")
    monkeypatch.setattr(sys, "stdout", stream)
    main(command)
    text = raw.getvalue().decode("utf-8")
    assert "\r\r\n" not in text
    assert text.endswith("\r\n")
    assert all(text.splitlines())


@responses.activate
def test_variable_left_out_is_named_in_a_warning(capsys):
    """This function checks that a mistyped variable id is named, but not in the printed CSV."""
    add_route(
        f"data/by-unit/{KRAKOWSKI}",
        "data_by_unit_011212000000_en",
        params=query(
            [("var-id", "72305"), ("var-id", "60559"), ("var-id", "999999999")], page=0
        ),
    )
    add_measures()
    with pytest.warns(UserWarning, match="999999999"):
        main(["data-by-unit", KRAKOWSKI, "72305", "60559", "999999999"])
    assert "999999999" not in capsys.readouterr().out


@responses.activate
@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["72305", "--years", ""], "at least one year"),
        (["72305.7"], "whole numbers"),
        (["abc"], "whole numbers"),
    ],
)
def test_bad_arguments_exit_1_without_a_request(args, message, capsys):
    """This function checks that empty years and a variable id with decimals are refused."""
    with pytest.raises(SystemExit) as info:
        main(["data-by-variable", *args])
    assert info.value.code == 1
    assert message in capsys.readouterr().err
    assert len(responses.calls) == 0


@responses.activate
def test_expected_error_exits_1(capsys):
    """This function checks that an API error prints one line and exits 1."""
    add_route(f"variables/{POPULATION}", "error_not_found", status=404)
    add_route("subjects/search", "error_not_found", status=404)
    with pytest.raises(SystemExit) as info:
        main(["search-subjects", "nope"])
    assert info.value.code == 1
    assert "Error: BDL request" in capsys.readouterr().err


def test_bad_years_exit_1(capsys):
    """This function checks that a malformed ``--years`` is an expected error."""
    with pytest.raises(SystemExit):
        main(["data-by-variable", "1", "--years", "20x4"])
    assert "Error: Years must be" in capsys.readouterr().err


def test_cli_returns_none(monkeypatch):
    """This function checks that the console-script entry point returns None (exit status 0)."""
    calls = []
    monkeypatch.setattr(cli_module, "main", lambda: calls.append(1) or "text")
    assert cli() is None
    assert calls == [1]


def test_utf8_pipes(monkeypatch):
    """This function checks that redirected streams are switched to UTF-8; a console is left alone."""
    piped = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "__stdout__", piped)
    monkeypatch.setattr(sys, "__stderr__", None)
    cli_module._utf8_pipes()
    assert piped.encoding == "utf-8"


def test_module_entry_point_runs_cli():
    """This function checks that ``python -m gusbdl`` runs the same ``cli`` as the console script."""
    import gusbdl.__main__ as module_main  # For the python -m entry module

    assert module_main.cli is cli
