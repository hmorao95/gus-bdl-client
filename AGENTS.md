# Agent guide

Instructions for AI coding agents working in this repository. Human contributors
may find it useful too.

## What this is

`gus-bdl-client` (import name `gusbdl`, command `gus-bdl`) is a small, typed
Python wrapper around the API of the Local Data Bank (BDL) of Statistics Poland
(GUS), `https://bdl.stat.gov.pl/api/v1`, documented at
<https://api.stat.gov.pl/Home/BdlApi?lang=en>. It covers the subject tree,
variables, territorial units (with TERYT codes), the dictionaries (levels,
attributes, measures, aggregates, years) and the data by variable and by unit,
as tidy or wide pandas/polars frames, with a python-fire CLI.

Layout:

- `src/gusbdl/`: the package.
  - `client.py`: `BDLClient`, a subclass of wrapkit's `BaseClient` (which
    brings the session, `close` and `with`, the User-Agent, timeout, retries,
    the throttle, the `X-ClientId` key header and its masking, and the opt-in
    cache), with the BDL's own parts declared as settings and hooks
    (`_rate_limit`, `_throttle_key`, `_repr_fields`, `_announce`, `_check`),
    the `_get` choke point, paging, frames and the limits.
  - `codes.py`: pure helpers, no HTTP: the attribute table
    (`ATTRIBUTES`, `MISSING_ATTRIBUTES`), the territorial `LEVELS`,
    `teryt_code` and `parse_years`.
  - `exceptions.py`: `BDLError` and its subclasses.
  - `cli.py`: the Fire CLI (`BDLCLI`; `main`, which returns the command's
    value for callers and tests; `cli`, the console-script entry point
    (`gusbdl.cli:cli`), which returns `None` so a successful command exits 0
    and switches redirected stdout/stderr to UTF-8).
  - `__main__.py`: only runs `cli()`, for `python -m gusbdl`.
  - `__init__.py`: re-exports the public API; `py.typed` marks it typed.
- `tests/`: network-mocked pytest suite; `tests/fixtures/` holds real answers
  recorded on 2026-12-11 and a few synthetic ones (see its `NOTICE.md`).
  `tests/test_live.py` is the one live smoke test (`-m live`).
- `docs/`: the Sphinx site (built in CI, published to GitHub Pages).
- `examples/`: runnable examples (they call the live API).

Shared plumbing comes from [`wrapkit`](https://github.com/hmorao95/wrapkit),
from PyPI (`wrapkit>=0.11,<0.12`): the client base class
(`wrapkit.client.BaseClient`), the package logger, `RedactFilter` and CLI
logging, the CLI runner (`wrapkit.cli.run`) with `as_text` and `resolve_out`,
the disk cache, retries, the throttle with its daily ledger, the User-Agent,
the tidy shape (`tidy_frame`, `empty_tidy`), `snake`, polars conversion and
file writes (`wrapkit.io.write_frame`). Fix shared bugs there, release it,
then raise the bound here. The BDL is not SDMX; `wrapkit.sdmx` is not used.

## Setup

Managed with [uv](https://docs.astral.sh/uv/). One command:

```bash
uv sync
```

`.python-version` pins the local environment to Python 3.12, the minimum
supported version. CI sets `UV_PYTHON` for each job. On Windows, deep checkout
paths break mypy and deptry ("filename too long"): run
`git config core.longpaths true`, and if needed point uv at a short
environment path with `UV_PROJECT_ENVIRONMENT`.

```bash
uv run gus-bdl levels
uv run python -m gusbdl --help
```

The API works without a key. The optional key comes from the
`GUS_BDL_CLIENT_ID` environment variable (or `client_id=`); it is sent as the
`X-ClientId` header, registered with the logger's `RedactFilter`, left out of
the cache and of the throttle's ledger name. Never put it in a URL, a log, a
fixture or a commit.

## Quality gate (must pass before every commit)

CI runs exactly these; run them locally first:

```bash
uv run ruff check .
uv run ruff format --check .
uv run codespell src tests docs README.md CHANGELOG.md
uv run deptry src
uv run interrogate -c pyproject.toml src tests         # docstring coverage >= 95%
uv run mypy                                             # strict
uv run ty check
uv run pytest                                           # coverage >= 95%; also checks pyproject == CITATION == README
uv run --group docs sphinx-build -W --keep-going -b html docs docs/_build/html
uv lock --check
```

The pre-commit hooks run most of these checks too. Run them with
`uvx pre-commit run --all-files`, or `uvx pre-commit install` once to run them
on every commit. Every hook is pinned to a commit SHA; ruff and codespell match
the versions in `uv.lock`. Besides ruff, codespell, mypy, ty and the file
checks, they run validate-pyproject, uv-lock (the lockfile is current), zizmor
and actionlint (workflow security and correctness) and check-github-workflows
(the workflow schema).

`docs/usage.md` mirrors the README from "Usage" to "Errors": keep them in
step. Do not weaken the gate to make it pass. Fix the code, or if a rule is
genuinely wrong for a line, add a narrowly-scoped ignore with a comment.
Polish words that codespell mistakes for typos go in
`[tool.codespell] ignore-words-list`.

## Conventions

- **Docstrings**: Google style, enforced by `interrogate` and ruff `D`/`DOC`.
- **Typing**: `mypy --strict` and `ty check` must pass.
- **Exceptions**: assign the message to `msg`, then `raise` (ruff `EM`).
  Package errors derive from `BDLError`: `NotFoundError` (404),
  `BDLHTTPError` (other refusals, with the API's `errorCode`),
  `QuotaExceededError` (429), `BlockedError` (an HTML page). A malformed
  success answer is a `ValueError`.
- **HTTP**: every request goes through `BDLClient._get`, which adds
  `format=json`, `lang` and `Accept` and calls `BaseClient._send`: cache
  lookup, retries with the shared `Throttle` and `RETRY_POLICY` (5xx and
  transport errors only; never 429), then `BDLClient._check` (HTML check,
  error mapping, JSON-object check), then the cache store, so only JSON
  objects are cached. The base class adds the User-Agent
  (`force_user_agent`: even through a caller's session) and the key as the
  `X-ClientId` header (`key_header`). The key decides the limit: `_rate_limit`
  and `_throttle_key` pick the registered or anonymous one. Paged requests go
  through `_paged` (`page-size=100`).
- **Limits**: `ANONYMOUS_LIMIT` / `REGISTERED_LIMIT` encode the published
  limits (see below). Do not loosen them; never add code that waits out a
  multi-hour 429 or tries to get past an HTML challenge.
- **Cache**: off by default (`cache_dir=None`, the owner's rule). Keep it off.
- **Frames**: list methods return the API's fields as snake_case columns
  (lists joined with ", "); data methods return the tidy shape
  (`TIDY_DIMS`), with `teryt` and the attribute flags, sorted by variable,
  unit, then date.

## Writing for human readers

Code comments, docstrings, the docs, changelog entries, commit messages and PR
descriptions are read later by someone who was not in the session that wrote
them. Write for that person.

- Base what you write on the final code and on facts you have checked. Start
  with the behaviour a user sees, or the problem being fixed, then explain the
  implementation. Use the real names of functions, files and parameters.
- Leave out discarded alternatives, intermediate edits, which tools or local
  commands were run, branch or draft status and the history of the session,
  unless the reader needs them.
- A PR description says what changed and why. Don't list the checks CI already
  runs; add what a reviewer cannot see in CI, such as a run against the live
  API or a decision about the data terms.
- Keep existing comments that are still useful; change them only when your
  change makes them wrong.
- Before finishing, reread each text you changed as someone without the
  session's context.

## Code review

- Be thorough. Report bugs, regressions, missing or weak tests, unclear code,
  needless complexity and departures from this guide.
- Number the findings, order them from most to least severe, give the file and
  line of each and mark each one blocking or non-blocking.
- Review the change: don't report unrelated problems that were already there.
  The rules in this guide that only concern an agent's workflow don't apply to
  human authors.

## The API, as found

Checked live on 11 December 2026 with 18 small, sequential requests (2 to
10 s apart), plus the live smoke test. Three `units/search` requests were
refused with HTTP 429 ("Maximum admitted 1000 per 12 h") while requests just
before and after succeeded: the anonymous quota is counted per address, this
address had apparently used it up through other traffic, and the count seems
to be kept per server node. So `units/search`, `units/{id}`, `aggregates`,
`years`, `subjects?parent-id=` and `variables?subject-id=` were not seen live;
their fixtures are synthetic, in the documented shapes, and the code reads
them generically.

### Limits and terms

- **Published limits** (API page and the methods description PDF, section
  2.3, both read 2026-12-11): anonymous 5/s, 100/15 min, 1,000/12 h,
  10,000/7 d; with a key 10/s, 500/15 min, 5,000/12 h, 50,000/7 d.
- `ANONYMOUS_LIMIT = RateLimit(requests_per_second=5, per_hour=400,
  per_day=1000)`: 9 s spacing (100 per 15 min) and a rolling 24-hour count of
  1,000 (so no 12-hour window holds more than 1,000, and 7 days at most
  7,000). `REGISTERED_LIMIT = RateLimit(10, per_hour=2000, per_day=5000)`:
  1.8 s spacing. Throttle keys: `bdl.stat.gov.pl` and
  `bdl.stat.gov.pl-registered`.
- **Headers**: every answer carries `X-Rate-Limit-Limit: 7d`,
  `X-Rate-Limit-Remaining` and `X-Rate-Limit-Reset` (the 7-day window only).
  The remaining counts jumped between 9997 and 9999 across consecutive
  requests, so the counters look per server node; they are not used.
- **Quota answer**: HTTP 429, `{"errorResult": "API calls quota exceeded!
  Maximum admitted 1000 per 12 h."}` and `Retry-After: 21724 sec` (a number
  with a ` sec` suffix, which `wrapkit.http.RetryPolicy` does not parse).
  The client raises `QuotaExceededError` with `retry_after` parsed.
- **Key**: free registration on the API page; sent as the `X-ClientId`
  header (a 36-character string).
- **Terms**: data under CC BY 4.0 (API page); the Statistics Poland copyright
  page asks that the source be given; the API's regulations (methods
  description, section 3) make access free and prohibit overloading the
  service.
- No bot challenge was met. Answers set two session cookies
  (`cookie`, `cookiesession1`); the client ignores them.

### Endpoints and parameters

- Parameters are kebab-case in practice (`page-size`, `unit-level`,
  `var-id`, `parent-id`, `subject-id`, `unit-parent-id`, `aggregate-id`),
  though the methods PDF writes them in camelCase. `year` and `var-id` repeat.
- `format=json` and `lang=en|pl` on every request. Answers are
  `application/json; charset=utf-8` with `Cache-Control: public,max-age=1800`
  and an `ETag`.
- **Paging**: `page` (from 0) and `page-size` (1 to 100; 101 gives HTTP 412,
  `errorCode` 8). Paged answers have `totalRecords` and `links` (`first`,
  `self`, `next`, `last`); `subjects` and `units` also `page` and `pageSize`,
  `data/by-variable` does not. `levels`, `attributes`, `measures` (and, per the docs,
  `aggregates`, `years`) are not paged: `{totalRecords, results}`.
- `measures`: 76 units of measurement, `{id, name, description}` (`26`,
  `person`, `number of persons`).
- `subjects`: `{id, name, hasVariables, children[], levels[]}` (top-level
  categories have no `parentId`); ids `K..` (category), `G..` (group), `P..`
  (subgroup with variables). 33 top-level subjects.
- `variables/search?name=`: matches the labels; "population" matched 1,757
  variables. Objects: `{id, subjectId, n1, n2?, level, measureUnitId,
  measureUnitName}`. `variables/{id}` adds `years[]` (72305: 1995 to 2025).
- `units?level=2`: `{id, name, parentId, level, hasDescription}`; names are
  Polish upper case (`MAŁOPOLSKIE`) even with `lang=en`, but some words are
  translated (`POLAND`, `Nowy Wiśnicz - urban area` for `Nowy Wiśnicz -
  miasto`).
- `units?parent-id=` returns every level below the unit, not only its children
  (seen 2026-12-25: 328 units of levels 3 to 6 for `011200000000`).
- Level 6 has the urban part (type 4) and the rural part (type 5) of each
  urban-rural gmina (type 3) as units of their own, and the ids of gminas that
  changed type, each with its own years: 4,180 units for variable 72305, all
  years. A total is types 1, 2 and 3 (or 1, 2, 4 and 5), as the description of
  aggregate 1 says. Without `unit-level` all levels come (4,412 units for 2024;
  both seen 2026-12-25).
- `levels`: names are Polish even with `lang=en` ("Poziom Województw").
- `attributes`: 18 flags `{id, name, symbol, description}`; `name` is what is
  displayed (`value`, `0`, `-`, `- or 0`). Copied into `ATTRIBUTES`.
- `data/by-variable/{id}?unit-level=&year=`: `{totalRecords, links,
  variableId, measureUnitId, aggregateId, lastUpdate (null), results: [{id,
  name, values: [{year: "2023", val: 3429632, attrId: 1}]}]}`. The year is a
  string.
- `data/by-unit/{id}?var-id=&year=`: `{totalRecords, unitId, unitName,
  aggregateId, results: [{id, measureUnitId, lastUpdate, values: [...]}]}`. An
  unknown `var-id` is left out of a 200 answer (seen 2026-12-25), so
  `data_by_unit` warns.
- **Errors**: `{"errors": [{errorResult, errorReason, errorSolution,
  errorCode, errorHelp}]}`; an unknown variable is HTTP 404 with `errorCode`
  3.
- **Unit ids**: 12 digits = macroregion (2), voivodeship (2), region (1),
  subregion (2), powiat (2), gmina (2), gmina type (1). Voivodeship + powiat +
  gmina + type is TERYT (`011212001011` is 1201011, Bochnia). Checked on the
  voivodeship ids seen live (12, 24, 08) and the methods PDF's example
  `011212001011`; the powiat/gmina rule follows from that layout.

## Tests

- Never hit the network. Register routes with `responses` through
  `tests/conftest.py`'s `add_route`, with `query(...)` for the exact query
  (it appends paging, `format` and `lang`); unregistered URLs fail the test.
  Data calls also need `add_measures()`.
- `last_page()` drops a page's `next` link; tests edit `load()`ed fixtures in
  memory for other cases.
- CLI tests drive `gusbdl.cli.main([...])` with an argv list.
- `tests/conftest.py` loads `wrapkit.testing` (`pytest_plugins`); its
  autouse fixture turns on `wrapkit_sleeps` (sleeps recorded, not slept; the
  clock moves only by them), `wrapkit_fresh_throttles` (fresh throttle
  history, daily ledgers in the test's folder) and `isolated_home` (the
  default cache under a temporary home), and clears `GUS_BDL_CLIENT_ID`;
  `cli_logger_fixture` undoes any CLI logging setup after each test.
- The live smoke test is marked `live`: `uv run pytest` deselects it, and
  `uv run pytest -m live` runs it (two requests).

## Dependencies

- Runtime deps with `uv add <pkg>`; dev/typing deps in their groups.
- A dependency used only at runtime by pandas (`pyarrow`) is listed in
  `[tool.deptry.per_rule_ignores] DEP002`.

## Citation and data terms

Keep `CITATION.cff` and the README citation in step with each release, and the
README "Data and terms" section true: MIT covers the code only; the data are
CC BY 4.0 from Statistics Poland; no data ship in the package (the sdist and
wheel leave `tests/` out).

## Git and releases

- Work on a branch, open a PR, and squash-merge once CI is green.
- **Commit as the repo owner.** Do not skip hooks or bypass signing.
- **Releasing** (SemVer): move the `[Unreleased]` changelog items under a new
  version; bump **`pyproject.toml`**, **`CITATION.cff`** (`version`,
  `date-released`), **`src/gusbdl/__init__.py`**, the README citation and
  **`uv.lock`**; commit, push, wait for CI; `git tag -a vX.Y.Z` and
  `gh release create vX.Y.Z`.
- Publishing a GitHub release runs `.github/workflows/publish.yml` (no manual
  trigger): it checks that the tag, `pyproject`, `CITATION` and
  `__version__` agree, then `uv build` and `uv publish` through PyPI Trusted
  Publishing in the `pypi` environment. Actions are pinned to commit SHAs;
  Dependabot keeps them current, proposing a release once it is seven days old
  (`cooldown` in `.github/dependabot.yml`).
