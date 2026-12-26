"""
This module provides the HTTP client for the Statistics Poland (GUS) Local Data Bank (BDL) API.

The public entry point is :class:`BDLClient`. It wraps the JSON API at
``https://bdl.stat.gov.pl/api/v1``: the subject tree, variables, territorial
units, the small dictionaries (levels, attributes, measures, aggregates,
years) and the data, by variable or by unit. Lists are returned as
:class:`pandas.DataFrame` objects with snake_case columns; data come in the
tidy long shape shared with the author's other wrappers, with unit names,
TERYT codes and the BDL's attribute flags, or as a wide pivot.
"""

from __future__ import annotations  # For postponed evaluation of annotations

import re  # For the Retry-After pattern
import warnings  # For naming the variables an answer leaves out
from importlib import metadata  # For the installed version in the User-Agent
from numbers import Real  # For variable ids that are numbers
from pathlib import Path  # For the package folder, skipped in warnings
from typing import (
    TYPE_CHECKING,  # For type-only imports
    Any,  # For untyped JSON values
    Literal,  # For the frame shape options
    overload,  # For the typed data overloads
    override,  # For marking BaseClient hook overrides
)
from urllib.parse import urlencode  # For encoding the logged query

import pandas as pd  # For building and pivoting DataFrames
from wrapkit.client import BaseClient  # For the shared HTTP client base
from wrapkit.frames import as_polars as _to_polars  # For converting results to polars
from wrapkit.frames import (
    empty_tidy,  # For the empty tidy frame
    snake,  # For snake_case columns
    tidy_frame,  # For the shared tidy shape
)
from wrapkit.http import (
    RateLimit,  # For the request limits
    RetryPolicy,  # For the retry rules
    user_agent,  # For the User-Agent string
)
from wrapkit.log import package_logger  # For the package logger

from gusbdl.codes import (
    ATTRIBUTES,  # For flag symbols
    MISSING_ATTRIBUTES,  # For not-available flags
    parse_years,  # For year arguments
    teryt_code,  # For TERYT codes
)
from gusbdl.exceptions import (
    BDLError,  # For the client's error class
    BDLHTTPError,  # For non-success answers
    BlockedError,  # For HTML answers instead of JSON
    NotFoundError,  # For unknown subjects, variables and units
    QuotaExceededError,  # For used-up request quotas
)

if TYPE_CHECKING:
    from collections.abc import Iterable  # For the iterable argument type hints

    import polars as pl  # For the polars DataFrame type hint
    import requests  # For the session and response type hints
    from wrapkit.cache import CacheDir  # For the cache folder type hint

DEFAULT_BASE_URL = "https://bdl.stat.gov.pl/api/v1"
DEFAULT_TIMEOUT = 60.0
# Cached answers (opt-in) stay fresh for a day: the BDL is updated a few times
# a week, and the API itself sends ``Cache-Control: max-age=1800``.
DEFAULT_CACHE_TTL = 24 * 3600.0

#: The environment variable read for the optional API key (``X-ClientId``).
CLIENT_ID_ENV = "GUS_BDL_CLIENT_ID"

#: The languages the API answers in.
LANGUAGES = ("en", "pl")

#: The largest page the API serves (``page-size`` outside 1-100 is refused).
PAGE_SIZE = 100

# At most this many variables go into one ``data/by-unit`` request, to keep
# the URL short (a client choice; the API documents no maximum).
_VARS_PER_REQUEST = 50

_LIMITS_PAGE = "https://api.stat.gov.pl/Home/BdlApi?lang=en"

#: The anonymous limits, read 2026-12-11 at :data:`_LIMITS_PAGE` and in the
#: API's methods description: 5 requests per second, 100 per 15 minutes, 1,000
#: per 12 hours and 10,000 per 7 days. ``per_hour=400`` spaces requests 9 s
#: apart, so no 15-minute window can hold more than 100; the rolling 24-hour
#: ``per_day=1000`` keeps every 12-hour window (and the 7-day one) within its
#: limit too.
ANONYMOUS_LIMIT = RateLimit(
    requests_per_second=5.0,
    per_hour=400,
    per_day=1000,
    source=f"BDL anonymous limits: 5/s, 100/15 min, 1000/12 h, 10000/7 d ({_LIMITS_PAGE}, read 2026-12-11)",
)

#: The limits with a free API key: 10 per second, 500 per 15 minutes, 5,000
#: per 12 hours and 50,000 per 7 days (same sources). ``per_hour=2000`` spaces
#: requests 1.8 s apart.
REGISTERED_LIMIT = RateLimit(
    requests_per_second=10.0,
    per_hour=2000,
    per_day=5000,
    source=f"BDL registered limits: 10/s, 500/15 min, 5000/12 h, 50000/7 d ({_LIMITS_PAGE}, read 2026-12-11)",
)

# Retries for transient failures (5xx, dropped connections). HTTP 429 is not
# retried: the BDL sends it when a quota is used up, with a Retry-After of
# hours written as "21724 sec", and every retry would count against the quota.
RETRY_POLICY = RetryPolicy(statuses=frozenset({500, 502, 503, 504}))

#: The dimension columns of the tidy data frames, between ``date`` and ``value``.
TIDY_DIMS = (
    "variable_id",
    "unit_id",
    "unit_name",
    "teryt",
    "attr_id",
    "attr_symbol",
)

# The package logger. As a library it only emits records; its NullHandler keeps
# them silent until an application (or the CLI, see ``gusbdl.cli``)
# attaches a handler.
_log = package_logger("gusbdl")

# The Retry-After the API sends with HTTP 429: "21724 sec".
_SECONDS = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:s|sec|seconds)?\s*$", re.IGNORECASE)

# Warnings point at the first line outside this folder: the caller's.
_PACKAGE = str(Path(__file__).parent)
# How many variables without data a warning names; it only counts the others.
_NAMED = 10

_HTTP_TOO_MANY = 429
_HTTP_NOT_FOUND = 404

try:
    _VERSION = metadata.version("gus-bdl-client")
except metadata.PackageNotFoundError:  # pragma: no cover - only in a bare checkout
    _VERSION = "0.0.0"

USER_AGENT = user_agent(
    "gus-bdl-client", _VERSION, "https://github.com/hmorao95/gus-bdl-client"
)


class BDLClient(BaseClient):
    """
    This class is a thin, typed wrapper over the GUS Local Data Bank (BDL) API.

    The session, User-Agent, timeout, retries, the ``X-ClientId`` key header
    with its masking, the throttle and the opt-in cache come from
    :class:`wrapkit.client.BaseClient`.

    Example:
        >>> client = BDLClient()
        >>> df = client.data_by_variable(72305, unit_level=2, years=[2023, 2024])
        >>> df.columns.tolist()
        ['date', 'variable_id', 'unit_id', 'unit_name', 'teryt', 'attr_id', 'attr_symbol', 'value', 'unit']

    The client can be used as a context manager to ensure the underlying HTTP
    session is closed::

        with BDLClient(lang="pl") as client:
            client.search_variables("ludność")
    """

    distribution = "gus-bdl-client"
    project_url = "https://github.com/hmorao95/gus-bdl-client"
    default_base_url = DEFAULT_BASE_URL
    default_timeout = DEFAULT_TIMEOUT
    retry_policy = RETRY_POLICY
    logger = _log
    error_class = BDLError
    key_env = CLIENT_ID_ENV
    key_header = "X-ClientId"
    default_cache_ttl = DEFAULT_CACHE_TTL
    # The client's User-Agent is sent even through a caller's session.
    force_user_agent = True
    # The limit and the throttle key depend on the key: see _rate_limit and
    # _throttle_key.

    def __init__(  # ruff: ignore[too-many-parameters] - keyword-only configuration
        self,
        *,
        lang: str = "en",
        client_id: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        session: requests.Session | None = None,
        requests_per_second: float | None = None,
        cache_dir: CacheDir = None,
        cache_ttl: float = DEFAULT_CACHE_TTL,
    ) -> None:
        """
        This method configures the client.

        Args:
            lang: Language of names and labels, ``"en"`` (default) or ``"pl"``
                (case-insensitive). The level names are always Polish. Unit
                names are Polish too, but with ``"en"`` some words in them are
                translated (``POLAND``, ``Nowy Wiśnicz - urban area``), so
                join on unit ids, not on names.
            client_id: The free BDL API key, sent as the ``X-ClientId`` header
                for the higher registered limits. When ``None`` (default) it is
                read from the ``GUS_BDL_CLIENT_ID`` environment variable; an
                empty value means anonymous use. It is never logged or cached.
            base_url: Root URL of the API.
            timeout: Per-request timeout in seconds.
            session: An existing :class:`requests.Session` to reuse. When
                omitted, the client creates and owns one.
            requests_per_second: Request rate. ``None`` (default) or ``0``
                means as fast as :data:`ANONYMOUS_LIMIT` (or
                :data:`REGISTERED_LIMIT` with a key) allows; a slower rate is
                allowed. Every client in the process shares one budget.
            cache_dir: Directory of an on-disk answer cache. Off by default
                (``None``): every call asks the API. Pass a folder, or
                :data:`wrapkit.cache.DEFAULT_CACHE_DIR` for ``~/.cache/gusbdl``.
            cache_ttl: Seconds a cached answer stays fresh (a day by default).

        Raises:
            ValueError: If ``lang`` is not ``"en"`` or ``"pl"``.
            RateLimitError: If ``requests_per_second`` is faster than the
                limit allows (``wrapkit.http.RateLimitError``).
        """  # ruff: ignore[extraneous-docstring-exception] - RateLimitError propagates from wrapkit Throttle
        language = str(lang).strip().lower()
        if language not in LANGUAGES:
            msg = f"lang must be one of {', '.join(LANGUAGES)}, got {lang!r}."
            raise ValueError(msg)
        self.lang = language
        super().__init__(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            session=session,
            api_key=client_id,
            requests_per_second=requests_per_second,
            cache_dir=cache_dir,
            cache_ttl=cache_ttl,
        )
        self.limit = self._rate_limit()
        # Measure (unit of measurement) names by id, fetched once on demand.
        self._measures: dict[int, str] | None = None

    @property
    def registered(self) -> bool:
        """This method tells whether the client sends an API key (and so uses the higher limits)."""
        return self._api_key is not None

    @override
    def _repr_fields(self) -> dict[str, object]:
        """
        This method returns what ``repr`` shows: the language and whether a key is set.

        Returns:
            ``lang`` and ``registered``, never the key.
        """
        return {"lang": self.lang, "registered": self.registered}

    # -- low-level ---------------------------------------------------------

    @override
    def _rate_limit(self) -> RateLimit:
        """
        This method returns the limit for this client: the registered one with a key.

        Returns:
            :data:`REGISTERED_LIMIT` or :data:`ANONYMOUS_LIMIT`.
        """
        return REGISTERED_LIMIT if self.registered else ANONYMOUS_LIMIT

    @override
    def _throttle_key(self) -> str:
        """
        This method returns the key the throttle shares its history under.

        One throttle per limit, shared by every client in the process; the
        key names the limit, not the API key, so no secret reaches the name
        of the daily ledger file.

        Returns:
            ``"bdl.stat.gov.pl-registered"`` with a key, else
            ``"bdl.stat.gov.pl"``.
        """
        return "bdl.stat.gov.pl-registered" if self.registered else "bdl.stat.gov.pl"

    @override
    def _announce(
        self,
        method: str,
        label: str,
        pairs: list[tuple[str, Any]],
        body: object = None,
    ) -> None:
        """
        This method logs a request at DEBUG: method, path and the URL-encoded query.

        Args:
            method: The HTTP method.
            label: The request's path.
            pairs: Its query parameters (the key is a header, never here).
            body: The request body (none: every request is a GET).
        """
        del body
        self.logger.debug("%s %s %s", method, label, urlencode(pairs))

    @override
    def _check(self, resp: requests.Response, label: str) -> None:
        """
        This method refuses an answer that is not a JSON object, with the package's errors.

        An HTML page raises :class:`BlockedError` and an error status
        :class:`QuotaExceededError` (429), :class:`NotFoundError` (404) or
        :class:`BDLHTTPError`. This runs on every answer from the network,
        before the opt-in cache stores it, so only JSON objects are cached.

        Args:
            resp: The answer.
            label: The request's path (unused: the messages quote the URL).

        Raises:
            ValueError: If a success answer is not a JSON object.
        """
        _check_not_html(resp)
        if not resp.ok:
            _raise_for_error(resp)
        try:
            payload = resp.json()
        except ValueError as exc:
            msg = f"BDL answered {resp.url} with a body that is not JSON."
            raise ValueError(msg) from exc
        if not isinstance(payload, dict):
            msg = f"Unexpected BDL answer from {resp.url}: expected a JSON object."
            raise ValueError(msg)  # ruff: ignore[type-check-without-type-error] - a malformed answer is a ValueError, as elsewhere

    def _get(self, path: str, params: list[tuple[str, str]] | None = None) -> Any:
        """
        This method performs a GET request (or reads the cache) and returns the JSON object.

        Args:
            path: The path below the base URL, such as ``"subjects"``.
            params: Query parameters, in order; ``format`` and ``lang`` are
                added.

        Returns:
            The decoded JSON object.

        Raises:
            ValueError: If a success answer is not a JSON object.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by _check
        query = [*(params or []), ("format", "json"), ("lang", self.lang)]
        headers = {"Accept": "application/json"}
        return self._send("GET", path, params=query, headers=headers, cache=True).json()

    def _paged(
        self, path: str, params: list[tuple[str, str]] | None = None
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """
        This method fetches every page of a paged request.

        Pages of :data:`PAGE_SIZE` records are requested until the answer has
        no ``next`` link, an empty page comes back, or ``totalRecords`` are in.

        Args:
            path: The path below the base URL.
            params: Query parameters without paging.

        Returns:
            The first page's object (with ``results`` removed) and all
            results, in the API's order.
        """
        results: list[dict[str, Any]] = []
        head: dict[str, Any] = {}
        page = 0
        while True:
            query = [
                *(params or []),
                ("page-size", str(PAGE_SIZE)),
                ("page", str(page)),
            ]
            payload = self._get(path, query)
            batch = _results(payload)
            if page == 0:
                head = {k: v for k, v in payload.items() if k != "results"}
            results.extend(batch)
            total = payload.get("totalRecords")
            has_next = bool((payload.get("links") or {}).get("next"))
            if (
                not batch
                or not has_next
                or (isinstance(total, int) and len(results) >= total)
            ):
                break
            page += 1
        _log.debug("%s: %d records in %d page(s)", path, len(results), page + 1)
        return head, results

    # -- subjects ----------------------------------------------------------

    def subjects(self, parent_id: str | None = None) -> pd.DataFrame:
        """
        This method lists subjects: the top level, or the children of one subject.

        Subjects form the BDL's thematic tree: categories (``K3``), groups
        (``G7``) and subgroups (``P2137``), whose variables hold the data.

        Args:
            parent_id: The parent subject's id; ``None`` for the top level.

        Returns:
            One row per subject: ``id``, ``name``, ``parent_id`` (missing at
            the top), ``has_variables``, ``children`` (comma-separated ids),
            ``levels`` (the territorial levels with data) and, for subgroups,
            ``dimensions`` and ``years``.
        """
        params = [("parent-id", parent_id)] if parent_id else []
        return _frame(self._paged("subjects", params)[1])

    def search_subjects(self, name: str) -> pd.DataFrame:
        """
        This method finds subjects whose name contains a text.

        Args:
            name: A fragment of the subject name (in the client's language).

        Returns:
            The matching subjects, as :meth:`subjects` returns them.
        """
        return _frame(self._paged("subjects/search", [("name", name)])[1])

    def subject(self, subject_id: str) -> dict[str, Any]:
        """
        This method fetches one subject.

        Args:
            subject_id: Its id, such as ``"K3"`` or ``"P2137"``.

        Returns:
            The API's object for it (``id``, ``name``, ``parentId``,
            ``children``, ``levels``, ``hasVariables`` and more).

        Raises:
            NotFoundError: If there is no such subject.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by _get
        return dict(self._get(f"subjects/{subject_id}"))

    def subject_tree(
        self, subject_id: str | None = None, max_depth: int | None = None
    ) -> pd.DataFrame:
        """
        This method walks the subject tree below a subject (or from the top).

        Each subject with children costs one more request (more for long
        lists), and the whole tree has hundreds of subjects: at the
        anonymous rate (one request every 9 s) that is an hour or more, so
        start from a category or set ``max_depth``.

        Args:
            subject_id: The subject to start below; ``None`` for the top
                level.
            max_depth: How many levels to descend (``1`` = the children
                only); ``None`` for all.

        Returns:
            The subjects, depth first, as :meth:`subjects` returns them, plus
            ``depth`` (1 for the first level fetched).

        Raises:
            ValueError: If ``max_depth`` is less than 1.
        """
        if max_depth is not None and max_depth < 1:
            msg = f"max_depth must be 1 or more, got {max_depth!r}."
            raise ValueError(msg)
        rows: list[dict[str, Any]] = []
        self._walk(subject_id, 1, max_depth, rows)
        frame = _frame(rows)
        _log.info("Walked %d subjects", len(frame))
        return frame

    def _walk(
        self,
        parent_id: str | None,
        depth: int,
        max_depth: int | None,
        rows: list[dict[str, Any]],
    ) -> None:
        """
        This method appends the subjects below ``parent_id`` to ``rows``, depth first.

        Args:
            parent_id: The parent subject, or ``None`` for the top level.
            depth: The depth of the subjects fetched now.
            max_depth: The deepest level to fetch, or ``None``.
            rows: Collects the subjects' objects, each with ``depth``.
        """
        params = [("parent-id", parent_id)] if parent_id else []
        for item in self._paged("subjects", params)[1]:
            rows.append({**item, "depth": depth})
            if item.get("children") and (max_depth is None or depth < max_depth):
                self._walk(str(item["id"]), depth + 1, max_depth, rows)

    # -- variables ---------------------------------------------------------

    def variables(
        self,
        subject_id: str | None = None,
        *,
        level: int | None = None,
        years: int | str | Iterable[int] | None = None,
    ) -> pd.DataFrame:
        """
        This method lists variables, usually those of one subgroup.

        Args:
            subject_id: The subject (subgroup) id, such as ``"P2137"``.
            level: Only variables available at this territorial level.
            years: Only variables with data in these years (see
                :func:`parse_years`).

        Returns:
            One row per variable: ``id``, ``subject_id``, ``n1`` to ``n5``
            (the dimension labels), ``level``, ``measure_unit_id``,
            ``measure_unit_name`` and ``name`` (the labels joined with
            ``" | "``).
        """
        params = _variable_params(subject_id, level, years)
        return _with_name(_frame(self._paged("variables", params)[1]))

    def search_variables(
        self,
        name: str,
        *,
        subject_id: str | None = None,
        level: int | None = None,
        years: int | str | Iterable[int] | None = None,
    ) -> pd.DataFrame:
        """
        This method finds variables whose labels (``n1`` to ``n5``) contain a text.

        Broad words match many variables ("population" matches about 1,750),
        each page of 100 a request; narrow the search with ``subject_id``,
        ``level`` or ``years``.

        Args:
            name: The text to look for, in the client's language.
            subject_id: Only variables of this subject.
            level: Only variables available at this territorial level.
            years: Only variables with data in these years.

        Returns:
            The matching variables, as :meth:`variables` returns them.
        """
        params = [("name", name), *_variable_params(subject_id, level, years)]
        return _with_name(_frame(self._paged("variables/search", params)[1]))

    def variable(self, var_id: int) -> dict[str, Any]:
        """
        This method fetches one variable's description.

        Args:
            var_id: The variable id, such as ``72305``.

        Returns:
            The API's object: ``id``, ``subjectId``, ``n1``..., ``level``,
            ``measureUnitId``, ``measureUnitName`` and ``years``.

        Raises:
            NotFoundError: If there is no such variable.
            ValueError: If ``var_id`` is not a whole number.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by _get and _var_id
        return dict(self._get(f"variables/{_var_id(var_id)}"))

    # -- units -------------------------------------------------------------

    def units(
        self, parent_id: str | None = None, *, level: int | None = None
    ) -> pd.DataFrame:
        """
        This method lists territorial units, by parent and/or level.

        Args:
            parent_id: Only units below this unit, at every level: for a
                voivodeship its regions, subregions, powiats and gminas. Add
                ``level`` for one level, or keep the rows whose ``parent_id``
                is this unit for those right under it.
            level: Only units of this level (see :data:`~gusbdl.codes.LEVELS`).
                Level 6 also lists the urban and the rural part of each
                urban-rural gmina (see :meth:`data_by_variable`).

        Returns:
            One row per unit: ``id`` (the 12-digit BDL id), ``name``,
            ``parent_id``, ``level``, ``has_description``, ``teryt`` (see
            :func:`teryt_code`) and, where the API sends it, ``kind``.
        """
        params: list[tuple[str, str]] = []
        if parent_id:
            params.append(("parent-id", parent_id))
        if level is not None:
            params.append(("level", str(int(level))))
        return _with_teryt(_frame(self._paged("units", params)[1]))

    def search_units(
        self,
        name: str,
        *,
        level: int | None = None,
        years: int | str | Iterable[int] | None = None,
        kind: str | None = None,
    ) -> pd.DataFrame:
        """
        This method finds territorial units whose name contains a text.

        Args:
            name: A fragment of the unit name. Names are Polish, upper-case
                for voivodeships and subregions; with ``lang="en"`` some words
                in them are translated.
            level: Only units of this level.
            years: Only units that existed in these years.
            kind: Only units of this kind (the gmina type digit: ``"1"``
                urban, ``"2"`` rural, ``"3"`` urban-rural, and ``"4"`` the
                urban and ``"5"`` the rural part of an urban-rural gmina).

        Returns:
            The matching units, as :meth:`units` returns them.
        """
        params = [("name", name)]
        if level is not None:
            params.append(("level", str(int(level))))
        params.extend(("year", str(y)) for y in parse_years(years) or [])
        if kind:
            params.append(("kind", str(kind)))
        return _with_teryt(_frame(self._paged("units/search", params)[1]))

    def unit(self, unit_id: str) -> dict[str, Any]:
        """
        This method fetches one territorial unit.

        Args:
            unit_id: The 12-digit BDL unit id, such as ``"011200000000"``.

        Returns:
            The API's object, with ``teryt`` added.

        Raises:
            NotFoundError: If there is no such unit.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by _get
        item = dict(self._get(f"units/{unit_id}"))
        item["teryt"] = teryt_code(str(item.get("id", unit_id)))
        return item

    # -- dictionaries ------------------------------------------------------

    def levels(self) -> pd.DataFrame:
        """
        This method lists the territorial levels (the API names them in Polish only).

        Returns:
            ``id`` and ``name``, such as ``2`` and ``"Poziom Województw"``.
        """
        return _frame(_results(self._get("levels")))

    def attributes(self) -> pd.DataFrame:
        """
        This method lists the attribute flags that qualify each value (``attrId``).

        Returns:
            ``id``, ``name`` (what is shown: ``value``, ``0``, ``-``),
            ``symbol`` and ``description``.
        """
        return _frame(_results(self._get("attributes")))

    def measures(self) -> pd.DataFrame:
        """
        This method lists the units of measurement.

        Returns:
            ``id`` and ``name``, such as ``26`` and ``"person"``.
        """
        return _frame(_results(self._get("measures")))

    def aggregates(self) -> pd.DataFrame:
        """
        This method lists the aggregation levels (``aggregate_id`` of the data requests).

        Returns:
            One row per aggregate, with ``id``, ``name`` and its other fields.
        """
        return _frame(_results(self._get("aggregates")))

    def years(self) -> pd.DataFrame:
        """
        This method lists the years the BDL holds data for.

        Returns:
            One row per year, with ``id`` and the API's other fields.
        """
        return _frame(_results(self._get("years")))

    def _measure_names(self) -> dict[int, str]:
        """
        This method returns the names of the units of measurement, fetched once.

        Returns:
            Measure id to name.
        """
        if self._measures is None:
            rows = _results(self._get("measures"))
            self._measures = {int(r["id"]): str(r.get("name", "")) for r in rows}
        return self._measures

    # -- data --------------------------------------------------------------

    @overload
    def data_by_variable(
        self,
        var_id: int,
        *,
        unit_level: int | None = ...,
        years: int | str | Iterable[int] | None = ...,
        unit_parent_id: str | None = ...,
        aggregate_id: int | None = ...,
        mask_missing: bool = ...,
        wide: bool = ...,
        as_polars: Literal[False] = ...,
    ) -> pd.DataFrame: ...

    @overload
    def data_by_variable(
        self,
        var_id: int,
        *,
        unit_level: int | None = ...,
        years: int | str | Iterable[int] | None = ...,
        unit_parent_id: str | None = ...,
        aggregate_id: int | None = ...,
        mask_missing: bool = ...,
        wide: bool = ...,
        as_polars: Literal[True],
    ) -> pl.DataFrame: ...

    def data_by_variable(  # ruff: ignore[too-many-parameters] - keyword-only filters
        self,
        var_id: int,
        *,
        unit_level: int | None = None,
        years: int | str | Iterable[int] | None = None,
        unit_parent_id: str | None = None,
        aggregate_id: int | None = None,
        mask_missing: bool = True,
        wide: bool = False,
        as_polars: bool = False,
    ) -> pd.DataFrame | pl.DataFrame:
        """
        This method fetches one variable for many territorial units.

        One request per 100 units, plus one for the names of the units of
        measurement (once per client). Population (``72305``) at level 6 takes
        about 40 for one year and 42 for every year.

        Level 6 holds more than the whole gminas: the BDL also returns the
        urban part (id ending in ``4``) and the rural part (``5``) of each
        urban-rural gmina (``3``), so a sum over the level counts their people
        twice. Every row is passed on; to count everybody once, keep the urban
        (``1``), rural (``2``) and urban-rural (``3``) gminas::

            units = client.data_by_variable(72305, unit_level=6, years=2024)
            gminas = units[units["unit_id"].str[-1].isin(["1", "2", "3"])]

        The filter is for level 6 only: the ids of the levels above end in
        ``0``, and their units are not split this way.

        A gmina that changed its type has a new id from that year on, and the
        old id keeps the years before.

        Args:
            var_id: The variable id, such as ``72305`` (population, total).
            unit_level: The territorial level (see :data:`~gusbdl.codes.LEVELS`), such as
                ``2`` for voivodeships. With ``None`` the API returns every
                level, from Poland to the gminas, in one frame.
            years: The years (see :func:`parse_years`); ``None`` for all, and
                an empty selection is an error.
            unit_parent_id: Only units below this unit (12-digit id).
            aggregate_id: The aggregation level (see :meth:`aggregates`).
            mask_missing: Turn the values flagged as not available
                (:data:`~gusbdl.codes.MISSING_ATTRIBUTES`) into NaN (default).
            wide: Pivot to one row per unit (``unit_id``, ``unit_name``,
                ``teryt``) and one column per year.
            as_polars: Return a :class:`polars.DataFrame` (requires the
                ``polars`` extra).

        Returns:
            The tidy shape: ``date`` (1 January of the year), ``variable_id``,
            ``unit_id``, ``unit_name``, ``teryt``, ``attr_id``,
            ``attr_symbol``, ``value`` (``float64``) and ``unit`` (the unit of
            measurement), sorted by unit, then date. With ``wide=True``, one
            row per unit and one column per year.

        Raises:
            NotFoundError: If there is no such variable.
            ValueError: If ``var_id`` is not a whole number, or ``years`` is
                empty or malformed.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by _get, _var_id and parse_years
        variable_id = _var_id(var_id)
        params: list[tuple[str, str]] = []
        if unit_level is not None:
            params.append(("unit-level", str(int(unit_level))))
        if unit_parent_id:
            params.append(("unit-parent-id", unit_parent_id))
        if aggregate_id is not None:
            params.append(("aggregate-id", str(int(aggregate_id))))
        params.extend(("year", str(y)) for y in parse_years(years) or [])
        head, results = self._paged(f"data/by-variable/{variable_id}", params)
        measure = self._measure_name(head.get("measureUnitId"))
        rows = [
            _row(value, str(variable_id), unit, measure, mask_missing=mask_missing)
            for unit in results
            for value in unit.get("values") or []
        ]
        frame = _tidy(rows)
        _log.info(
            "Fetched %d values of variable %s for %d units",
            len(frame),
            variable_id,
            len(results),
        )
        if wide:
            frame = _units_by_year(frame)
        return _to_polars(frame, "gus-bdl-client") if as_polars else frame

    @overload
    def data_by_unit(
        self,
        unit_id: str,
        var_ids: int | str | Iterable[int],
        *,
        years: int | str | Iterable[int] | None = ...,
        aggregate_id: int | None = ...,
        mask_missing: bool = ...,
        wide: bool = ...,
        as_polars: Literal[False] = ...,
    ) -> pd.DataFrame: ...

    @overload
    def data_by_unit(
        self,
        unit_id: str,
        var_ids: int | str | Iterable[int],
        *,
        years: int | str | Iterable[int] | None = ...,
        aggregate_id: int | None = ...,
        mask_missing: bool = ...,
        wide: bool = ...,
        as_polars: Literal[True],
    ) -> pl.DataFrame: ...

    def data_by_unit(  # ruff: ignore[too-many-parameters] - keyword-only filters
        self,
        unit_id: str,
        var_ids: int | str | Iterable[int],
        *,
        years: int | str | Iterable[int] | None = None,
        aggregate_id: int | None = None,
        mask_missing: bool = True,
        wide: bool = False,
        as_polars: bool = False,
    ) -> pd.DataFrame | pl.DataFrame:
        """
        This method fetches several variables for one territorial unit.

        Variables are asked for 50 at a time, plus one request for the names
        of the units of measurement (once per client).

        The API leaves out a variable it does not know without an error (in
        :meth:`data_by_variable` such an id is a :class:`NotFoundError`), so a
        ``UserWarning`` names the variables that have no row in the answer. It
        comes once per call, with the first ten ids and the number of the
        others, and also for a variable that only has no data for these years.
        To switch it off::

            warnings.filterwarnings("ignore", message="No data came back")

        Args:
            unit_id: The 12-digit BDL unit id, such as ``"011200000000"``.
            var_ids: One variable id, a comma-separated string, or an
                iterable of ids.
            years: The years (see :func:`parse_years`); ``None`` for all, and
                an empty selection is an error.
            aggregate_id: The aggregation level (see :meth:`aggregates`).
            mask_missing: Turn the values flagged as not available into NaN.
            wide: Pivot to ``date`` plus one column per variable id.
            as_polars: Return a :class:`polars.DataFrame`.

        Returns:
            The tidy shape (see :meth:`data_by_variable`), sorted by variable,
            then date. With ``wide=True``, ``date`` plus one column per
            variable id.

        Raises:
            NotFoundError: If there is no such unit.
            ValueError: If ``var_ids`` or ``years`` is empty or malformed.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by _get, _var_ids and parse_years
        ids = _var_ids(var_ids)
        base: list[tuple[str, str]] = []
        if aggregate_id is not None:
            base.append(("aggregate-id", str(int(aggregate_id))))
        base.extend(("year", str(y)) for y in parse_years(years) or [])
        rows: list[dict[str, Any]] = []
        for start in range(0, len(ids), _VARS_PER_REQUEST):
            chunk = ids[start : start + _VARS_PER_REQUEST]
            params = [*(("var-id", str(v)) for v in chunk), *base]
            head, results = self._paged(f"data/by-unit/{unit_id}", params)
            unit = {"id": head.get("unitId", unit_id), "name": head.get("unitName")}
            for variable in results:
                measure = self._measure_name(variable.get("measureUnitId"))
                rows.extend(
                    _row(
                        value,
                        str(variable.get("id")),
                        unit,
                        measure,
                        mask_missing=mask_missing,
                    )
                    for value in variable.get("values") or []
                )
        frame = _tidy(rows)
        received = set(frame["variable_id"])
        _log.info(
            "Fetched %d values of %d variables for unit %s",
            len(frame),
            len(received),
            unit_id,
        )
        if missing := [str(v) for v in ids if str(v) not in received]:
            # A log record alone is not shown unless the caller set up logging.
            names = ", ".join(missing[:_NAMED])
            if len(missing) > _NAMED:
                names += f" and {len(missing) - _NAMED} more"
            msg = (
                f"No data came back for variable(s) {names} of unit {unit_id}: "
                "the BDL does not know the id, or has no data for this unit and "
                "these years."
            )
            warnings.warn(msg, UserWarning, skip_file_prefixes=(_PACKAGE,))
        if wide:
            frame = _variables_by_date(frame)
        return _to_polars(frame, "gus-bdl-client") if as_polars else frame

    def _measure_name(self, measure_id: Any) -> str | None:
        """
        This method returns the name of a unit of measurement, if known.

        Args:
            measure_id: The ``measureUnitId`` of an answer, or ``None``.

        Returns:
            Its name, or ``None``.
        """
        if measure_id is None:
            return None
        return self._measure_names().get(int(measure_id))


# --------------------------------------------------------------------------- #
# Private helpers
# --------------------------------------------------------------------------- #


def _check_not_html(response: requests.Response) -> None:
    """
    This function refuses an HTML answer (a bot challenge, block or maintenance page).

    Args:
        response: The answer.

    Raises:
        BlockedError: If the answer is an HTML page.
    """
    content_type = response.headers.get("Content-Type", "").lower()
    if "html" in content_type:
        msg = (
            f"BDL answered {response.url} with an HTML page (HTTP "
            f"{response.status_code}) instead of JSON: a bot challenge, a block "
            "or maintenance. Not retrying; try again later, in a browser if needed."
        )
        raise BlockedError(msg)


def _raise_for_error(response: requests.Response) -> None:
    """
    This function turns a non-success answer into the package's exception.

    The API answers errors with ``{"errors": [{"errorResult", "errorReason",
    "errorSolution", "errorCode", "errorHelp"}]}``, and a used-up quota with
    HTTP 429, ``{"errorResult": "API calls quota exceeded! ..."}`` and a
    ``Retry-After`` such as ``21724 sec``.

    Args:
        response: The failed response.

    Raises:
        QuotaExceededError: For HTTP 429.
        NotFoundError: For HTTP 404.
        BDLHTTPError: Otherwise.
    """
    try:
        body = response.json()
    except ValueError:
        body = None
    detail, code = _error_detail(body)
    if not detail:
        detail = " ".join(response.text.split())[:200]
    if response.status_code == _HTTP_TOO_MANY:
        raise QuotaExceededError(
            detail or "too many requests",
            _retry_seconds(response.headers.get("Retry-After")),
        )
    if response.status_code == _HTTP_NOT_FOUND:
        raise NotFoundError(response.status_code, response.url, detail, code)
    raise BDLHTTPError(response.status_code, response.url, detail, code)


def _error_detail(body: Any) -> tuple[str, int | None]:
    """
    This function extracts the message and code of an error answer.

    Args:
        body: The decoded JSON, or ``None``.

    Returns:
        The ``errorResult`` text (empty if none) and the ``errorCode``.
    """
    if not isinstance(body, dict):
        return "", None
    errors = body.get("errors")
    first = errors[0] if isinstance(errors, list) and errors else body
    if not isinstance(first, dict):
        return "", None
    code = first.get("errorCode")
    return str(first.get("errorResult") or ""), code if isinstance(code, int) else None


def _retry_seconds(header: str | None) -> float | None:
    """
    This function reads the API's ``Retry-After`` (``"21724 sec"`` or a plain number).

    Args:
        header: The header, if any.

    Returns:
        The seconds, or ``None`` if absent or unreadable.
    """
    if not header:
        return None
    match = _SECONDS.match(header)
    return float(match.group(1)) if match else None


def _results(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """
    This function returns an answer's ``results`` list.

    Args:
        payload: The decoded answer.

    Returns:
        Its result objects (an empty list if there are none).

    Raises:
        ValueError: If ``results`` is not a list of objects.
    """
    results = payload.get("results") or []
    if isinstance(results, list) and all(isinstance(r, dict) for r in results):
        return results
    msg = "Unexpected BDL answer: 'results' is not a list of objects."
    raise ValueError(msg)


def _cell(value: Any) -> Any:
    """
    This function flattens a JSON value for a frame cell: lists become comma-separated text.

    Args:
        value: A field's value.

    Returns:
        The value, with a list joined by ``", "``.
    """
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return value


def _frame(results: list[dict[str, Any]]) -> pd.DataFrame:
    """
    This function builds a frame from result objects, with snake_case column names.

    Args:
        results: The API's objects.

    Returns:
        One row per object; list fields as comma-separated text.
    """
    rows = [{snake(k): _cell(v) for k, v in item.items()} for item in results]
    return pd.DataFrame(rows)


def _with_name(frame: pd.DataFrame) -> pd.DataFrame:
    """
    This function adds ``name``: a variable's labels ``n1`` to ``n5`` joined by ``" | "``.

    Args:
        frame: A variables frame.

    Returns:
        The frame with ``name`` (unchanged when it is empty).
    """
    if frame.empty:
        return frame
    labels = [c for c in ("n1", "n2", "n3", "n4", "n5") if c in frame.columns]
    frame["name"] = [
        " | ".join(str(v) for v in row if isinstance(v, str) and v)
        for row in frame[labels].itertuples(index=False)
    ]
    return frame


def _with_teryt(frame: pd.DataFrame) -> pd.DataFrame:
    """
    This function adds ``teryt`` (see :func:`teryt_code`) to a units frame.

    Args:
        frame: A units frame.

    Returns:
        The frame with ``teryt`` (unchanged when it is empty).
    """
    if frame.empty:
        return frame
    frame["teryt"] = pd.Series(
        [teryt_code(str(i)) for i in frame["id"]], dtype="string", index=frame.index
    )
    return frame


def _variable_params(
    subject_id: str | None, level: int | None, years: int | str | Iterable[int] | None
) -> list[tuple[str, str]]:
    """
    This function builds the shared filters of the variable lists.

    Args:
        subject_id: The subject id, if any.
        level: The territorial level, if any.
        years: The years, if any.

    Returns:
        The query parameters.
    """
    params: list[tuple[str, str]] = []
    if subject_id:
        params.append(("subject-id", subject_id))
    if level is not None:
        params.append(("level", str(int(level))))
    params.extend(("year", str(y)) for y in parse_years(years) or [])
    return params


def _var_id(var_id: Any) -> int:
    """
    This function reads one variable id.

    pandas turns a column of ids with a gap into decimals, so ``72305.0`` is
    taken as ``72305``; ``72305.7`` is refused rather than cut.

    Args:
        var_id: The id, as a whole number or its text.

    Returns:
        The id.

    Raises:
        ValueError: If it is not a whole number.
    """
    text = str(var_id).strip()
    if isinstance(var_id, Real):
        text = text.removesuffix(".0")
    if not text.isdecimal():
        msg = f"Variable ids must be whole numbers, got {var_id!r}."
        raise ValueError(msg)
    return int(text)


def _var_ids(var_ids: int | str | Iterable[int | str]) -> list[int]:
    """
    This function turns the ``var_ids`` argument into a list of distinct ids.

    Args:
        var_ids: One id, a comma-separated string, or an iterable of ids.

    Returns:
        The ids, in their first order.

    Raises:
        ValueError: If no id is given or one is not a whole number.
    """
    if isinstance(var_ids, (int, Real)):
        raw: list[Any] = [var_ids]
    elif isinstance(var_ids, str):
        raw = [p for p in var_ids.split(",") if p.strip()]
    else:
        raw = list(var_ids)
    ids = [_var_id(item) for item in raw]
    if not ids:
        msg = "Give at least one variable id."
        raise ValueError(msg)
    return list(dict.fromkeys(ids))


def _row(
    value: dict[str, Any],
    variable_id: str,
    unit: dict[str, Any],
    measure: str | None,
    *,
    mask_missing: bool,
) -> dict[str, Any]:
    """
    This function builds one tidy row from a ``{year, val, attrId}`` triple.

    Args:
        value: The triple.
        variable_id: The variable it belongs to.
        unit: The unit's ``id`` and ``name``.
        measure: The unit of measurement's name.
        mask_missing: Whether a not-available flag turns the value into NaN.

    Returns:
        The row.
    """
    attr = value.get("attrId")
    attr_id = int(attr) if attr is not None else None
    number = value.get("val")
    if mask_missing and attr_id in MISSING_ATTRIBUTES:
        number = None
    unit_id = str(unit.get("id") or "")
    return {
        "date": pd.Timestamp(year=int(value["year"]), month=1, day=1),
        "variable_id": variable_id,
        "unit_id": unit_id,
        "unit_name": unit.get("name"),
        "teryt": teryt_code(unit_id),
        "attr_id": None if attr_id is None else str(attr_id),
        "attr_symbol": _symbol(attr_id),
        "value": number,
        "unit": measure,
    }


def _symbol(attr_id: int | None) -> str | None:
    """
    This function returns the symbol of an attribute flag.

    Args:
        attr_id: The ``attrId``, or ``None``.

    Returns:
        Its symbol (such as ``"x"``), or ``None`` for a plain value or an
        unknown flag.
    """
    if attr_id is None:
        return None
    return ATTRIBUTES.get(attr_id, ("", ""))[0] or None


def _tidy(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """
    This function puts data rows into the tidy shape.

    Args:
        rows: Rows from :func:`_row`.

    Returns:
        The tidy frame, sorted by variable, unit, then date; an empty one
        with the tidy columns when there are no rows.
    """
    if not rows:
        return empty_tidy(TIDY_DIMS)
    # wrapkit applies the column order and dtypes (a missing name, flag or unit
    # becomes <NA>, a null value NaN). It sorts by every dimension before the
    # date, the attribute flags included, which would take a flagged year out of
    # its place in the series.
    frame = tidy_frame(pd.DataFrame(rows), TIDY_DIMS)
    order = ["variable_id", "unit_id", "date"]
    return frame.sort_values(order, kind="stable").reset_index(drop=True)


def _units_by_year(frame: pd.DataFrame) -> pd.DataFrame:
    """
    This function pivots a tidy frame to one row per unit and one column per year.

    Args:
        frame: A tidy frame of one variable.

    Returns:
        ``unit_id``, ``unit_name``, ``teryt``, then one column per year
        (``"2023"``, ...), sorted by unit id.
    """
    index = ["unit_id", "unit_name", "teryt"]
    if frame.empty:
        return pd.DataFrame({c: pd.Series(dtype="string") for c in index})
    table = frame.assign(year=frame["date"].dt.year.astype(str))
    values = table.pivot_table(
        index="unit_id", columns="year", values="value", aggfunc="first", dropna=False
    )
    values.columns = [str(c) for c in values.columns]
    # Pivot on the id alone (a multi-column index would cross every name with
    # every id), then put each unit's name and TERYT code back.
    labels = table.drop_duplicates("unit_id").set_index("unit_id")[index[1:]]
    return labels.join(values, how="right").reset_index()[[*index, *values.columns]]


def _variables_by_date(frame: pd.DataFrame) -> pd.DataFrame:
    """
    This function pivots a tidy frame to ``date`` plus one column per variable id.

    Args:
        frame: A tidy frame of one unit.

    Returns:
        The wide frame, sorted by date.
    """
    if frame.empty:
        return pd.DataFrame({"date": pd.Series(dtype="datetime64[ns]")})
    wide = frame.pivot_table(
        index="date",
        columns="variable_id",
        values="value",
        aggfunc="first",
        dropna=False,
    )
    wide.columns = [str(c) for c in wide.columns]
    return wide.reset_index()
