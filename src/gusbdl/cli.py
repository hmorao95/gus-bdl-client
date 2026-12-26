"""
This module provides the command-line interface for the :mod:`gusbdl` package, powered by python-fire.

`Fire <https://github.com/google/python-fire>`_ turns the :class:`BDLCLI`
class into a CLI: each public method becomes a subcommand and its parameters
become flags. ``--lang``, ``--log-level``, ``--log-file``,
``--requests-per-second``, ``--cache-dir`` and ``--no-cache`` are constructor
flags shared by every subcommand. The optional API key is read from the
``GUS_BDL_CLIENT_ID`` environment variable only, so it never shows in the
shell history.

Examples:
    Browse the subject tree and find variables::

        gus-bdl subjects
        gus-bdl subjects --parent-id K3
        gus-bdl search-variables "population" --level 2 --years 2024

    Find territorial units (with TERYT codes)::

        gus-bdl units --level 2
        gus-bdl search-units Kraków

    Data, as CSV on stdout or to a file (CSV, Excel or Parquet by extension)::

        gus-bdl data-by-variable 72305 --unit-level 2 --years 2020-2024
        gus-bdl data-by-variable 72305 --unit-level 2 --years 2024 --wide
        gus-bdl data-by-unit 011200000000 72305 60559 --output krakow.xlsx
"""

from __future__ import annotations  # For postponed evaluation of annotations

import io  # For rewrapping stdout and stderr as UTF-8
import sys  # For the standard output streams
from typing import TYPE_CHECKING, Any  # For type-only imports and Fire's untyped values

import requests  # For network errors reported as one line
from wrapkit.cli import (
    as_text,  # For CSV text
    resolve_out,  # For output paths
    run,  # For running Fire
    set_parse_fns,  # For taking arguments as text
)
from wrapkit.http import QuotaExhausted  # For the quota error reported as one line
from wrapkit.io import write_frame  # For writing frames to files
from wrapkit.log import (
    configure_logging,  # For attaching the CLI log handlers
    package_logger,  # For the package logger
)

from gusbdl.client import BDLClient  # For the client the CLI drives
from gusbdl.exceptions import BDLError  # For package errors reported as one line

if TYPE_CHECKING:
    import pandas as pd  # For the DataFrame type hint
    from wrapkit.cache import CacheDir  # For the cache folder type hint

# The package logger (the client logs to it); the CLI attaches its handlers here.
_log = package_logger("gusbdl")

# Marks the handlers the CLI installs, so reconfiguring replaces them instead of
# stacking duplicates.
_CLI_HANDLER_FLAG = "_gusbdl_cli_handler"

# Boolean flags, pinned to ``True`` so a bare flag works in any position.
_BOOL_FLAGS = ("wide", "no_cache", "keep_missing")

# Arguments taken as typed. Fire would read the search text ``births,deaths``
# as a tuple and the unit id ``000000000000`` (Poland) as the number 0.
_TEXT_PARAMS = ("name", "parent_id", "unit_parent_id", "output")


def _flatten(values: tuple[Any, ...]) -> list[str]:
    """
    This function flattens positional values Fire hands over into a list of text.

    Fire reads ``72305,60559`` (or ``[72305,60559]``) as one tuple (list)
    argument rather than two ids, so nested tuples and lists are unpacked.

    Args:
        values: The positional values, each a value or a tuple/list of them.

    Returns:
        The values, in order, as text.
    """
    flat: list[str] = []
    for value in values:
        if isinstance(value, (tuple, list)):
            flat.extend(str(v) for v in value)
        else:
            flat.append(str(value))
    return flat


def _years(value: Any) -> str | None:
    """
    This function turns the ``--years`` flag into the text :func:`gusbdl.parse_years` reads.

    Fire makes ``2024`` an int, ``2020,2024`` a tuple and ``2020-2024`` text.

    Args:
        value: What Fire parsed.

    Returns:
        The years as text (``"2020,2024"``), or ``None``.
    """
    if value is None:
        return None
    if isinstance(value, (tuple, list)):
        return ",".join(str(v) for v in value)
    return str(value)


def _csv(frame: pd.DataFrame) -> str:
    """
    This function renders a frame as the CSV text Fire prints, dates as ``YYYY-MM-DD``.

    Printing turns a line feed into the system's line end and Fire adds the
    last one: pandas' own would leave a blank line after every row in output
    redirected to a file on Windows.

    Args:
        frame: Any frame.

    Returns:
        The CSV text, without a line end after the last row.
    """
    text = frame.to_csv(index=False, date_format="%Y-%m-%d", lineterminator="\n")
    return text.removesuffix("\n")


def _emit(frame: pd.DataFrame, output: str | None) -> str:
    """
    This function returns a frame as CSV text, or writes it to a file and says so.

    Args:
        frame: The frame.
        output: A destination path (``.csv``, ``.xlsx``, ``.parquet`` or
            ``.json``), or ``None`` for CSV text. A bare file name goes into
            ``outputs/``.

    Returns:
        The CSV text, or a status line naming the file written.
    """
    if not output:
        return _csv(frame)
    path = write_frame(frame, resolve_out(str(output)))
    return f"Wrote {len(frame)} rows to {path}"


class BDLCLI:
    """This class queries the GUS Local Data Bank (BDL) from the command line."""

    def __init__(
        self,
        lang: str = "en",
        log_level: str = "WARNING",
        log_file: str | None = None,
        requests_per_second: float | None = None,
        cache_dir: str | None = None,
        no_cache: bool = False,
    ) -> None:
        """
        This method captures options shared by every subcommand and sets up logging.

        Args:
            lang: Language of names and labels (``en`` or ``pl``).
            log_level: Console log threshold: ``DEBUG``, ``INFO``, ``WARNING``
                (default, quiet) or ``ERROR``. Log lines go to stderr.
            log_file: Append a full DEBUG log with timestamps to this file.
            requests_per_second: Request rate; by default as fast as the BDL
                limits allow. A slower rate is fine; a faster one is an error.
            cache_dir: Cache answers in this directory (off by default).
            no_cache: Do not use a cache, even with ``--cache-dir``.
        """
        configure_logging(
            _log, log_level, str(log_file) if log_file else None, flag=_CLI_HANDLER_FLAG
        )
        # Stored privately so Fire does not expose them as their own subcommands.
        self._lang = str(lang)
        self._requests_per_second = requests_per_second
        self._cache_dir = cache_dir
        self._no_cache = no_cache

    def _client(self) -> BDLClient:
        """
        This method builds a client configured with the shared options.

        Returns:
            A new :class:`BDLClient` (the API key comes from the environment).
        """
        cache_dir: CacheDir = None
        if self._cache_dir and not self._no_cache:
            cache_dir = str(self._cache_dir)
        return BDLClient(
            lang=self._lang,
            requests_per_second=self._requests_per_second,
            cache_dir=cache_dir,
        )

    def subjects(self, parent_id: str | None = None) -> str:
        """
        This method lists subjects (the top level, or the children of ``--parent-id``).

        Args:
            parent_id: The parent subject id, such as ``K3``.

        Returns:
            The subjects as CSV text.
        """
        with self._client() as client:
            return _csv(client.subjects(as_text(parent_id)))

    def subject_tree(
        self, subject_id: str | None = None, max_depth: int | None = None
    ) -> str:
        """
        This method walks the subject tree below a subject (one request per branch).

        Args:
            subject_id: Where to start; the top level when omitted.
            max_depth: How many levels to descend.

        Returns:
            The subjects as CSV text, with their depth.
        """
        with self._client() as client:
            depth = int(max_depth) if max_depth is not None else None
            return _csv(client.subject_tree(as_text(subject_id), depth))

    def search_subjects(self, name: str) -> str:
        """
        This method finds subjects whose name contains a text.

        Args:
            name: The text.

        Returns:
            The matching subjects as CSV text.
        """
        with self._client() as client:
            return _csv(client.search_subjects(str(name)))

    def variables(
        self,
        subject_id: str,
        level: int | None = None,
        years: str | None = None,
    ) -> str:
        """
        This method lists the variables of a subject (subgroup), such as ``P2137``.

        Args:
            subject_id: The subject id.
            level: Only variables available at this territorial level.
            years: Only variables with data in these years (``2024``,
                ``2020,2024`` or ``2015-2020``).

        Returns:
            The variables as CSV text.
        """
        with self._client() as client:
            return _csv(
                client.variables(str(subject_id), level=level, years=_years(years))
            )

    def search_variables(
        self,
        name: str,
        subject_id: str | None = None,
        level: int | None = None,
        years: str | None = None,
    ) -> str:
        """
        This method finds variables whose labels contain a text.

        Args:
            name: The text.
            subject_id: Only variables of this subject.
            level: Only variables available at this territorial level.
            years: Only variables with data in these years.

        Returns:
            The matching variables as CSV text.
        """
        with self._client() as client:
            return _csv(
                client.search_variables(
                    str(name),
                    subject_id=as_text(subject_id),
                    level=level,
                    years=_years(years),
                )
            )

    def units(self, parent_id: str | None = None, level: int | None = None) -> str:
        """
        This method lists territorial units, with their TERYT codes.

        Args:
            parent_id: Only units below this 12-digit id, at every level.
            level: Only units of this level (0 Poland ... 6 gmina, with the
                urban and rural part of each urban-rural gmina).

        Returns:
            The units as CSV text.
        """
        with self._client() as client:
            return _csv(client.units(as_text(parent_id), level=level))

    def search_units(
        self,
        name: str,
        level: int | None = None,
        years: str | None = None,
        kind: str | None = None,
    ) -> str:
        """
        This method finds territorial units whose name contains a text.

        Args:
            name: The text.
            level: Only units of this level.
            years: Only units that existed in these years.
            kind: Only units of this kind (gmina type digit: 1 urban, 2 rural,
                3 urban-rural, 4 and 5 its urban and rural part).

        Returns:
            The matching units as CSV text.
        """
        with self._client() as client:
            return _csv(
                client.search_units(
                    str(name), level=level, years=_years(years), kind=as_text(kind)
                )
            )

    def levels(self) -> str:
        """
        This method lists the territorial levels.

        Returns:
            The levels as CSV text.
        """
        with self._client() as client:
            return _csv(client.levels())

    def attributes(self) -> str:
        """
        This method lists the attribute flags that qualify the values.

        Returns:
            The attributes as CSV text.
        """
        with self._client() as client:
            return _csv(client.attributes())

    def measures(self) -> str:
        """
        This method lists the units of measurement.

        Returns:
            The measures as CSV text.
        """
        with self._client() as client:
            return _csv(client.measures())

    def aggregates(self) -> str:
        """
        This method lists the aggregation levels.

        Returns:
            The aggregates as CSV text.
        """
        with self._client() as client:
            return _csv(client.aggregates())

    def years(self) -> str:
        """
        This method lists the years with data.

        Returns:
            The years as CSV text.
        """
        with self._client() as client:
            return _csv(client.years())

    def data_by_variable(  # ruff: ignore[too-many-parameters] - one flag per filter
        self,
        var_id: int,
        *,
        unit_level: int | None = None,
        years: str | None = None,
        unit_parent_id: str | None = None,
        aggregate_id: int | None = None,
        wide: bool = False,
        keep_missing: bool = False,
        output: str | None = None,
    ) -> str:
        """
        This method fetches one variable for many territorial units.

        Args:
            var_id: The variable id.
            unit_level: The territorial level (2 voivodeships, 5 powiats, 6
                gminas, ...); every level when omitted. Level 6 also has the
                urban and the rural part of each urban-rural gmina (unit ids
                ending in 4 and 5): leave them out of a sum.
            years: The years (``2024``, ``2020,2024`` or ``2015-2020``).
            unit_parent_id: Only units below this 12-digit id.
            aggregate_id: The aggregation level.
            wide: One row per unit, one column per year.
            keep_missing: Keep the placeholder values of not-available data
                instead of blanking them.
            output: Write to this file (CSV, Excel, Parquet or JSON by
                extension) instead of printing CSV.

        Returns:
            The data as CSV text, or a status line naming the file written.
        """
        with self._client() as client:
            frame = client.data_by_variable(
                var_id,
                unit_level=unit_level,
                years=_years(years),
                unit_parent_id=as_text(unit_parent_id),
                aggregate_id=aggregate_id,
                mask_missing=not keep_missing,
                wide=wide,
            )
        return _emit(frame, as_text(output))

    def data_by_unit(
        self,
        unit_id: str,
        *var_ids: int,
        years: str | None = None,
        aggregate_id: int | None = None,
        wide: bool = False,
        keep_missing: bool = False,
        output: str | None = None,
    ) -> str:
        """
        This method fetches several variables for one territorial unit.

        Args:
            unit_id: The 12-digit unit id (quote it, so the leading zero stays).
            *var_ids: The variable ids. One without data in the answer is
                named in a warning on stderr.
            years: The years (``2024``, ``2020,2024`` or ``2015-2020``).
            aggregate_id: The aggregation level.
            wide: ``date`` plus one column per variable.
            keep_missing: Keep the placeholder values of not-available data.
            output: Write to this file instead of printing CSV.

        Returns:
            The data as CSV text, or a status line naming the file written.
        """
        with self._client() as client:
            frame = client.data_by_unit(
                _unit_id(unit_id),
                ",".join(_flatten(var_ids)),
                years=_years(years),
                aggregate_id=aggregate_id,
                mask_missing=not keep_missing,
                wide=wide,
            )
        return _emit(frame, as_text(output))


def _unit_id(value: Any) -> str:
    """
    This function restores a unit id Fire read as a number.

    Fire turns ``011200000000`` into the int ``11200000000``, dropping the
    leading zero; a 12-digit id is padded back.

    Args:
        value: What Fire parsed.

    Returns:
        The id as text.
    """
    if isinstance(value, int) and not isinstance(value, bool):
        return f"{value:012d}"
    return str(value)


def main(argv: list[str] | None = None) -> Any:
    """
    This function is the entry point for the ``gus-bdl`` console script.

    Args:
        argv: Optional argument list; defaults to ``sys.argv`` when ``None``.
            Passing a list lets tests drive the CLI without touching argv.

    Returns:
        Whatever the invoked subcommand returns (also printed by Fire).

    Raises:
        SystemExit: With code 1 after printing a concise message for an expected
            error (API failure, used-up quota, the client's own daily count
            used up, network failure, unknown id,
            invalid arguments, an output path that cannot be written).
    """  # ruff: ignore[extraneous-docstring-exception] - raised by wrapkit's run
    set_parse_fns(BDLCLI, dict.fromkeys(_TEXT_PARAMS, str))
    return run(
        BDLCLI,
        name="gus-bdl",
        logger=_log,
        expected=(
            BDLError,
            QuotaExhausted,
            ValueError,
            requests.RequestException,
            OSError,
        ),
        argv=argv,
        bool_flags=_BOOL_FLAGS,
    )


def _utf8_pipes() -> None:
    """
    This function writes UTF-8 to stdout and stderr when they are pipes or files.

    On Windows, Python writes to a pipe or a file in the ANSI code page
    (cp1252), so Polish unit names piped to another program or redirected to
    a file arrive garbled. An interactive console is left alone: Python
    already writes Unicode to it. The original streams are changed, as
    colorama (imported with colorlog) wraps ``sys.stdout`` on Windows and
    writes through to them.
    """
    for stream in (sys.__stdout__, sys.__stderr__):
        if isinstance(stream, io.TextIOWrapper) and not stream.isatty():
            stream.reconfigure(encoding="utf-8")


def cli() -> None:
    """
    This function runs the ``gus-bdl`` console script (and ``python -m gusbdl``).

    The console-script wrapper passes the entry point's return value to
    ``sys.exit``, which would print a command's output a second time, to
    stderr, and exit with status 1. Fire has already printed it, so it is
    dropped here and a successful command exits 0. Piped output is UTF-8.
    """
    _utf8_pipes()
    main()
