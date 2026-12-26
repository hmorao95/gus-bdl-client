"""This module checks packaging metadata: versions agree and the package ships typed."""

from __future__ import annotations  # For postponed evaluation of annotations

from pathlib import Path  # For the repository root and its files

import pytest  # For parametrize

import gusbdl  # For the package version and exports

# Repository root (this file lives in ``tests/``).
ROOT = Path(__file__).resolve().parents[1]


def _pyproject_version() -> str:
    """This function returns the ``version`` declared in ``pyproject.toml``."""
    pyproject = (ROOT / "pyproject.toml").read_text("utf-8")
    return next(
        line.split('"')[1]
        for line in pyproject.splitlines()
        if line.startswith("version = ")
    )


def test_version_matches_citation():
    """This function checks that the pyproject and CITATION.cff versions agree."""
    citation = (ROOT / "CITATION.cff").read_text("utf-8")
    assert f'version: "{_pyproject_version()}"' in citation


def test_version_matches_package():
    """This function checks that ``gusbdl.__version__`` matches pyproject."""
    assert gusbdl.__version__ == _pyproject_version()


def test_version_matches_readme_citation():
    """This function checks that the README citation line names the pyproject version."""
    readme = (ROOT / "README.md").read_text("utf-8")
    assert f"(version {_pyproject_version()})" in readme


@pytest.mark.parametrize(
    "name", ["README.md", "docs/usage.md", "src/gusbdl/client.py", "src/gusbdl/cli.py"]
)
def test_documentation_fits_the_units_the_bdl_returns(name):
    """
    This function checks that no text repeats what the BDL's answers contradict.

    Level 6 is more than the 2,477 gminas, ``parent_id`` returns every level
    below a unit, and some words of the unit names are translated.
    """
    text = " ".join((ROOT / name).read_text("utf-8").split())
    for wrong in (
        "the 2,477 gminas",
        "directly below",
        "level names are Polish either way",
    ):
        assert wrong not in text
    assert "rural part" in text


@pytest.mark.parametrize("name", ["README.md", "docs/usage.md", "src/gusbdl/client.py"])
def test_documentation_shows_the_gmina_filter(name):
    """This function checks that the filter tested in ``test_client.py`` is the documented one."""
    text = (ROOT / name).read_text("utf-8")
    assert '["unit_id"].str[-1].isin(["1", "2", "3"])]' in text


def test_package_is_typed():
    """This function checks that the PEP 561 ``py.typed`` marker ships with the package."""
    assert (ROOT / "src" / "gusbdl" / "py.typed").is_file()


def test_public_api():
    """This function checks that everything in ``__all__`` is importable from the package."""
    for name in gusbdl.__all__:
        assert hasattr(gusbdl, name)
