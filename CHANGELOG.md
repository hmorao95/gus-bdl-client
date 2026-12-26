# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-26

### Fixed

- Tidy rows are in the documented order: variable, unit, then date. In every
  version so far the rows of a unit were sorted by attribute flag before the
  date, so a year with another flag than the rest (not available, preliminary,
  methodological change and so on) stood outside its series, usually at the
  end, and `diff()`, `shift()` or `tail()` used the wrong year without a
  message. The wide shape was right.
  **Stored files**: the rows and values are right, only their order is not, so
  nothing has to be fetched again. The files to look at are tidy ones in which
  the `date` of a unit goes back. Sort them, and run lags, differences and
  "last value" computations on them again. Read every column as text, or pandas
  drops the leading zero of the unit ids and sorts the variables as numbers:

  ```python
  table = pd.read_csv("old.csv", dtype=str, keep_default_na=False)
  table = table.sort_values(["variable_id", "unit_id", "date"])
  table.to_csv("old.csv", index=False)
  ```

  This gives the rows and the order of a file fetched now. A program that puts
  an old file and a new one side by side by row number must match them on these
  three columns instead.
- CSV printed by the command line and redirected to a file on Windows no longer
  has a blank line after every row (in Git Bash, an extra carriage return at the
  end of every line: `\r\r\n`). pandas skips them; polars read them as rows, or
  the last column as text. The text no longer ends with an empty line either.
  **Stored files** made with `>` on Windows: run the command again, or read and
  write the file with pandas as above, which removes both (leave the sorting out
  for anything but a tidy file, and add `encoding="utf-16"` to `read_csv` if
  Windows PowerShell stored the file that way). Files written with `--output`
  are not affected.
- `data_by_unit` gives a `UserWarning` that names the variables asked for that
  have no row in the answer. The BDL leaves an unknown id out without an error,
  so a mistyped one went unnoticed. It is one warning per call, with the first
  ten ids and the number of the others; a variable that only has no data for the
  unit or the years is named too. Where warnings are turned into errors, the
  call stops there;
  `warnings.filterwarnings("ignore", message="No data came back")` switches it
  off. The `INFO` log line counts the variables received, not those asked for.
  **Stored files** from `data_by_unit`: check that every variable you asked for
  is in them.
- An empty selection of years (`years=[]`, `""`, an empty range, `--years ""`)
  raises `ValueError` before any request. It fetched every year. **Stored
  files** written from such a call, or with its rows appended, hold years you
  did not ask for or hold years twice: fetch those again.
- `data_by_variable` labels a variable id that pandas turned into a decimal
  (`72305.0`, from a column with a gap) as `72305` in `variable_id`; it wrote
  `72305.0`. `data_by_unit` takes such an id too; it raised an error. An id
  with decimals, such as `72305.7`, is a `ValueError` in `data_by_variable`, in
  `variable` and on the command line; it was cut to `72305`. So is `True`, which
  was read as variable 1. The text `"72305.0"` is refused as before. **Stored
  files** with a point in `variable_id`: remove the `.0`; if other digits follow
  the point, the file holds the variable before the point, so fetch the one you
  meant.
- Documentation: level 6 is not just the 2,477 gminas. The BDL also returns the
  urban and the rural part of each urban-rural gmina, and the former ids of
  gminas that changed type: 4,180 units and 42 requests for population in every
  year, not 25 requests. A sum over the level counts the people of urban-rural
  gminas twice. The README, the usage guide and the docstrings now say so and
  give the line that keeps the whole gminas. The rows returned are the same as
  before. **Stored files** hold what the BDL sent. The ones to look at have
  units whose id ends in `4` or `5`: compute totals and means of level 6 again
  from the ids ending in `1`, `2` or `3`. Read a CSV file with
  `dtype={"unit_id": str}` for that.
- Documentation: `unit_level=None` returns every level in one frame;
  `units(parent_id)` returns the units of every level below the parent, not
  only its children; and with `lang="en"` some words in the unit names are
  translated, so join on `unit_id`.

### Changed

- The lock file uses wrapkit 0.11.8. The accepted range (`wrapkit>=0.11,<0.12`)
  is the same.

## [0.2.1] - 2026-12-24

### Changed

- Require wrapkit 0.11 (`wrapkit>=0.11,<0.12`). Nothing changes for users of this package: 0.11 adds a shared update engine (`wrapkit.incremental.update_frame`) that a later release may use.
- Require wrapkit 0.10 (`wrapkit>=0.10,<0.11`). `BDLClient` subclasses
  `BaseClient`, so every answer is now recorded with its time and hashes and
  the client can record and replay snapshots. Files it writes through
  `wrapkit.io.write_frame` are now the same bytes on every run and operating
  system (CSV with `\n` line endings).

### Fixed

- `gus-bdl search-subjects`, `search-variables` and `search-units` send the
  search text as typed. A text of single words joined by commas, such as
  `"births, deaths"`, was read as a Python tuple and sent as
  `('births', 'deaths')`, so the answer was an empty table with no error.
- `--parent-id 000000000000` and `--unit-parent-id 000000000000` (Poland) send
  the whole id; they sent `0`. A comma in `--output` stays in the file name.

## [0.2.0] - 2026-12-18

### Changed

- Require wrapkit 0.9 (`wrapkit>=0.9,<0.10`).
- Require wrapkit 0.8 (`wrapkit>=0.8,<0.9`).
- `BDLClient` is built on wrapkit's `BaseClient`, which now provides the
  session handling (`close`, `with`), User-Agent, timeout, retries, the
  throttle, the `X-ClientId` key header with its masking, and the opt-in
  cache; this requires wrapkit 0.7 (`wrapkit>=0.7,<0.8`). The constructor,
  methods, return values, exceptions and their messages, `repr` and the CLI
  are unchanged. Small differences: the client gains a `session` property
  and `user_agent` and `retries` attributes; a transport error is re-raised
  as a copy of the same type, with any key masked and without its chained
  cause; the DEBUG request line is also logged for a cache hit, and the
  cache-hit line names the full URL instead of the path; and cache entries
  now hold the whole answer (status, headers without cookies, and body)
  under a key that includes the base URL, so entries written by earlier
  versions are not read.
- Require wrapkit 0.6 (`wrapkit>=0.6,<0.7`), whose `write_frame`
  refuses Excel output to a `.xls` name instead of writing an `.xlsx`
  workbook under it.
- The documentation is published to GitHub Pages, at
  <https://hmorao95.github.io/gus-bdl-client/>: the Docs workflow deploys the
  site on pushes to `main` instead of keeping it as a run artifact.
- Code moved to the standard wrapper layout (`cli.py`, `client.py`,
  `exceptions.py`, `codes.py`): the Fire CLI (`BDLCLI`, `main`, `cli`) moved
  from `__main__.py` to `cli.py`, and the pure helpers (`teryt_code`,
  `parse_years`, `ATTRIBUTES`, `MISSING_ATTRIBUTES`, `LEVELS`) from
  `client.py` to the new `codes.py`; `tests/test_helpers.py` is now
  `tests/test_codes.py`. The console script now targets `gusbdl.cli:cli`.
  Public imports from `gusbdl` are unchanged.
- Pre-commit hooks are pinned to commit SHAs (ruff and codespell at the
  versions in `uv.lock`) and now also run validate-pyproject, uv-lock, zizmor,
  actionlint and check-github-workflows.
- `.gitattributes` stores text files with LF endings; an `.editorconfig` and a
  pull request template were added.
- Every import carries a comment on what the module uses it for, and every
  docstring summary starts with "This module", "This class", "This method" or
  "This function".

### Security

- The workflows no longer keep the GitHub token in the checkout
  (`persist-credentials: false`), and Dependabot waits seven days after a
  release before proposing it (`cooldown`).

## [0.1.0] - 2026-12-11

### Added

- `BDLClient`, a typed wrapper over the API of the Statistics Poland (GUS)
  Local Data Bank (`https://bdl.stat.gov.pl/api/v1`), in English or Polish
  (`lang="en"` or `"pl"`), usable as a context manager.
- Subjects: `subjects()` (top level or children), `search_subjects()`,
  `subject()` and `subject_tree()` (depth-first walk, with `max_depth`).
- Variables: `variables()` (by subject, level and years), `search_variables()`
  and `variable()`; frames carry a joined `name` of the labels `n1` to `n5`.
- Territorial units: `units()` (by parent and level), `search_units()` and
  `unit()`, each with its TERYT code; `teryt_code()` converts a 12-digit BDL
  unit id.
- Dictionaries: `levels()`, `attributes()`, `measures()`, `aggregates()` and
  `years()`.
- Data: `data_by_variable()` (one variable for many units, with
  `unit_level`, `years`, `unit_parent_id`, `aggregate_id`) and `data_by_unit()`
  (several variables for one unit), following the API's pages of 100, in the
  tidy shape (`date`, `variable_id`, `unit_id`, `unit_name`, `teryt`,
  `attr_id`, `attr_symbol`, `value`, `unit`) or wide, as pandas or polars.
- Attribute flags: `ATTRIBUTES` and `MISSING_ATTRIBUTES`; values flagged as
  not available become NaN (`mask_missing=True`).
- `parse_years()`: years as a number, list, comma-separated text or range.
- The BDL's published limits enforced by the throttle (`ANONYMOUS_LIMIT`,
  `REGISTERED_LIMIT`); an optional API key from `GUS_BDL_CLIENT_ID`, sent as
  `X-ClientId` and never logged or cached.
- `BDLError`, `BDLHTTPError`, `NotFoundError`, `QuotaExceededError` (HTTP 429,
  not retried) and `BlockedError` (an HTML page instead of JSON).
- Optional on-disk cache (off by default; one day) and retries of 5xx and
  dropped connections.
- The `gus-bdl` command line (python-fire): `subjects`, `subject-tree`,
  `search-subjects`, `variables`, `search-variables`, `units`, `search-units`,
  `levels`, `attributes`, `measures`, `aggregates`, `years`,
  `data-by-variable` and `data-by-unit`, with `--output` to CSV, Excel,
  Parquet or JSON.
- Network-free test suite on recorded real and synthetic answers, one opt-in
  live smoke test, Sphinx docs, CI, docs and release-triggered publish
  workflows.

[Unreleased]: https://github.com/hmorao95/gus-bdl-client/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/hmorao95/gus-bdl-client/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/hmorao95/gus-bdl-client/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/hmorao95/gus-bdl-client/compare/eeec9d50e484...v0.2.0
[0.1.0]: https://github.com/hmorao95/gus-bdl-client/tree/eeec9d50e484
