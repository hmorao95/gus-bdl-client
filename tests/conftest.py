"""Shared pytest fixtures for the gusbdl test-suite.

``tests/fixtures`` holds real answers of the BDL API recorded on 2026-12-11
(content unchanged) and a few small synthetic answers (``synthetic_*``) in the
shapes the API documents; see ``tests/fixtures/NOTICE.md``.
"""

from __future__ import annotations

import copy
import json
import logging
import time
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
import responses
import wrapkit.http
from responses import matchers

from gusbdl import BDLClient
from gusbdl.__main__ import _CLI_HANDLER_FLAG
from gusbdl.client import CLIENT_ID_ENV

if TYPE_CHECKING:
    from collections.abc import Iterator

# Root URL every mocked ``responses`` route is registered against.
BASE = "https://bdl.stat.gov.pl/api/v1"

# Where the recorded answers live.
FIXTURES = Path(__file__).parent / "fixtures"

# Ids used across the tests.
POPULATION = 72305  # population, total (persons)
KRAKOWSKI = "011212000000"  # subregion krakowski

_CACHE: dict[str, Any] = {}


def load(name: str) -> Any:
    """Return a fresh copy of a recorded answer.

    Args:
        name: The fixture's file name without ``.json``.

    Returns:
        The decoded JSON.
    """
    if name not in _CACHE:
        _CACHE[name] = json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))
    return copy.deepcopy(_CACHE[name])


def last_page(payload: Any) -> Any:
    """Drop the ``next`` link of a paged answer, so it is the only page.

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
    """Return the exact query of a request, as the client sends it.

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
    """Register a JSON answer, as the API sends it.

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
    """Register the (trimmed) list of units of measurement."""
    add_route("measures", "measures_en", params=query())


@pytest.fixture
def client() -> Iterator[BDLClient]:
    """Return an anonymous client without an on-disk cache."""
    with BDLClient(cache_dir=None, client_id="") as instance:
        yield instance


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the home directory at a temporary folder and clear the API key.

    ``DEFAULT_CACHE_DIR`` means ``~/.cache/gusbdl`` and the throttle keeps its
    daily ledger under ``~/.cache/wrapkit``: tests must not touch the real
    home directory, nor pick up a real key from the environment.
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv(CLIENT_ID_ENV, raising=False)


@pytest.fixture(autouse=True)
def _reset_package_logger() -> Iterator[None]:
    """Undo any CLI logging setup a test made, so tests stay independent."""
    yield
    log = logging.getLogger("gusbdl")
    for handler in list(log.handlers):
        if getattr(handler, _CLI_HANDLER_FLAG, False):
            log.removeHandler(handler)
            handler.close()
    log.setLevel(logging.NOTSET)


@pytest.fixture(autouse=True)
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record wrapkit's throttle and retry sleeps instead of sleeping.

    The throttle's request history is shared per key across clients, so it
    is also cleared, letting each test start with a fresh budget.

    Returns:
        The seconds each sleep asked for, in order.
    """
    recorded: list[float] = []
    fake_time = SimpleNamespace(
        sleep=recorded.append, monotonic=time.monotonic, time=time.time
    )
    monkeypatch.setattr(wrapkit.http, "time", fake_time)
    monkeypatch.setattr(wrapkit.http, "_SHARED", {})
    return recorded
