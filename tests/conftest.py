"""
This module provides shared pytest fixtures for the gusbdl test-suite.

``tests/fixtures`` holds real answers of the BDL API recorded on 2026-12-11
(content unchanged) and a few small synthetic answers (``synthetic_*``) in the
shapes the API documents; see ``tests/fixtures/NOTICE.md``.
"""

from __future__ import annotations  # For postponed evaluation of annotations

import copy  # For handing out fresh copies of answers
import json  # For reading answers and encoding bodies
from pathlib import Path  # For the fixtures folder and home paths
from typing import TYPE_CHECKING, Any  # For type-only imports and untyped JSON values

import pytest  # For fixtures and monkeypatching
import responses  # For registering mocked answers
from responses import matchers  # For matching the query parameters
from wrapkit.testing import cli_logger_fixture  # For wrapkit's CLI logger fixture

from gusbdl import BDLClient  # For the client fixture
from gusbdl.cli import (
    _CLI_HANDLER_FLAG,  # For the CLI handler flag the logger fixture resets
)
from gusbdl.client import CLIENT_ID_ENV  # For the API key's environment variable name

if TYPE_CHECKING:
    from collections.abc import Iterator  # For the generator fixture type hint

# wrapkit's fixtures: fresh throttles, recorded sleeps, an isolated home.
pytest_plugins = ["wrapkit.testing"]

# Root URL every mocked ``responses`` route is registered against.
BASE = "https://bdl.stat.gov.pl/api/v1"

# Where the recorded answers live.
FIXTURES = Path(__file__).parent / "fixtures"

# Ids used across the tests.
POPULATION = 72305  # population, total (persons)
KRAKOWSKI = "011212000000"  # subregion krakowski

_CACHE: dict[str, Any] = {}


def load(name: str) -> Any:
    """
    This function returns a fresh copy of a recorded answer.

    Args:
        name: The fixture's file name without ``.json``.

    Returns:
        The decoded JSON.
    """
    if name not in _CACHE:
        _CACHE[name] = json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))
    return copy.deepcopy(_CACHE[name])


def last_page(payload: Any) -> Any:
    """
    This function drops the ``next`` link of a paged answer, so it is the only page.

    Args:
        payload: A paged answer.

    Returns:
        The same answer without ``links.next``.
    """
    payload.get("links", {}).pop("next", None)
    return payload


def query(
    params: list[tuple[str, str]] | None = None,
    *,
    lang: str = "en",
    page: int | None = None,
) -> dict[str, Any]:
    """
    This function returns the exact query of a request, as the client sends it.

    Args:
        params: The request's own parameters (repeated names allowed).
        lang: The language.
        page: The page, for a paged request.

    Returns:
        The query parameters, repeated names as lists.
    """
    out: dict[str, Any] = {}
    pairs = list(params or [])
    if page is not None:
        pairs += [("page-size", "100"), ("page", str(page))]
    pairs += [("format", "json"), ("lang", lang)]
    for key, value in pairs:
        if key in out:
            existing = out[key]
            out[key] = (
                [*existing, value] if isinstance(existing, list) else [existing, value]
            )
        else:
            out[key] = value
    return out


def add_route(
    path: str,
    payload: Any,
    *,
    params: dict[str, Any] | None = None,
    status: int = 200,
    headers: dict[str, str] | None = None,
) -> responses.BaseResponse:
    """
    This function registers a JSON answer, as the API sends it.

    Args:
        path: The path below the base URL.
        payload: The JSON to serve (or a fixture name as ``str``).
        params: When given, the route only matches exactly this query.
        status: The HTTP status.
        headers: Extra response headers.

    Returns:
        The registered response, whose ``call_count`` tests can check.
    """
    data = load(payload) if isinstance(payload, str) else payload
    match = [matchers.query_param_matcher(params)] if params is not None else []
    return responses.add(
        responses.GET,
        f"{BASE}/{path}",
        body=json.dumps(data, ensure_ascii=False).encode("utf-8"),
        status=status,
        headers=headers or {},
        content_type="application/json; charset=utf-8",
        match=match,
    )


def add_measures() -> None:
    """This function registers the (trimmed) list of units of measurement."""
    add_route("measures", "measures_en", params=query())


@pytest.fixture
def client() -> Iterator[BDLClient]:
    """This function returns an anonymous client without an on-disk cache."""
    with BDLClient(cache_dir=None, client_id="") as instance:
        yield instance


@pytest.fixture(autouse=True)
def _isolated(
    isolated_home: Path,
    wrapkit_fresh_throttles: None,
    wrapkit_sleeps: list[float],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    This function isolates every test from the machine, the clock and the other tests.

    ``DEFAULT_CACHE_DIR`` means ``~/.cache/gusbdl``, so the home directory is
    a temporary folder; the throttles start with a fresh history and keep
    their daily ledgers in the test's folder; wrapkit's throttle and retry
    sleeps are recorded instead of slept; and a real key in the environment
    is not picked up.
    """
    monkeypatch.delenv(CLIENT_ID_ENV, raising=False)


# Undo any CLI logging setup a test made, so tests stay independent.
_reset_cli_logger = cli_logger_fixture("gusbdl", _CLI_HANDLER_FLAG)
