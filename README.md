# gus-bdl-client
*This project is independent and not affiliated with or endorsed by Statistics Poland (GUS).*
*It was built to make research data extraction from Statistics Poland (GUS) less burdensome and more reproducible: every request is rate-limited, logged and recorded with its provenance.*

[![Tests](https://github.com/hmorao95/gus-bdl-client/actions/workflows/ci.yml/badge.svg)](https://github.com/hmorao95/gus-bdl-client/actions/workflows/ci.yml)
[![Docs](https://github.com/hmorao95/gus-bdl-client/actions/workflows/docs.yml/badge.svg)](https://github.com/hmorao95/gus-bdl-client/actions/workflows/docs.yml)
[![PyPI](https://img.shields.io/pypi/v/gus-bdl-client.svg)](https://pypi.org/project/gus-bdl-client/)
[![Downloads](https://static.pepy.tech/badge/gus-bdl-client/month)](https://pepy.tech/projects/gus-bdl-client)
[![GitHub release](https://img.shields.io/github/v/release/hmorao95/gus-bdl-client)](https://github.com/hmorao95/gus-bdl-client/releases)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Checked with mypy](https://img.shields.io/badge/mypy-checked-2a6db2.svg)](https://mypy-lang.org/)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit)](https://github.com/pre-commit/pre-commit)
[![zizmor](https://img.shields.io/badge/%F0%9F%8C%88-zizmor-white?labelColor=white)](https://zizmor.sh/)
![Keep a Changelog](https://img.shields.io/badge/changelog-Keep%20a%20Changelog-orange.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)

A typed Python wrapper around the [API](https://api.stat.gov.pl/Home/BdlApi?lang=en)
of the Local Data Bank (Bank Danych Lokalnych, BDL) of Statistics Poland
(Główny Urząd Statystyczny, GUS).

The BDL is Poland's largest database of regional statistics: more than 40,000
variables on the economy, society and the environment, from 1995, for Poland,
its 16 voivodeships, regions, subregions, 380 powiats and 2,477 gminas (the
urban-rural ones also split into their urban and their rural part). This
wrapper:

- Browses the **subject tree** (`subjects`, `subject_tree`, `search_subjects`)
  and finds **variables** (`variables`, `search_variables`, `variable`).
- Lists and searches **territorial units** (`units`, `search_units`, `unit`),
  each with its **TERYT** code (voivodeship, powiat or gmina).
- Fetches **data by variable** for all units of a level (`data_by_variable`)
  and **data by unit** for several variables (`data_by_unit`), following the
  API's pages, as a tidy long frame or a wide pivot.
- Keeps the BDL's **attribute flags** (`attrId`: preliminary, confidential,
  not yet available, methodological change, ...) and blanks the placeholder
  values of data that are not available.
- Keeps within the BDL's **published request limits**, anonymous or with a
  free API key (`GUS_BDL_CLIENT_ID`), and stops with a clear error when a
  quota is used up.
- English or Polish labels (`lang="en"` or `"pl"`), a python-fire command
  line, and full typing (strict `mypy` and `ty`, PEP 561 `py.typed`).

## Installation

Python 3.12 or newer is required.

```bash
uv add gus-bdl-client
# or
pip install gus-bdl-client
```

Try it: the population of each voivodeship in 2024.

```bash
gus-bdl data-by-variable 72305 --unit-level 2 --years 2024
```

## Usage

```python
from gusbdl import BDLClient

# Use as a context manager so the HTTP session is closed for you.
with BDLClient(lang="en") as client:
    # The subject tree: categories (K), groups (G) and subgroups (P).
    client.subjects()  # the top level
    client.subjects("K3")  # the groups under a category
    client.subject_tree("K3", max_depth=2)  # walk below a category

    # Variables: of a subgroup, or by text in their labels.
    client.variables("P2137", years=2024)
    client.search_variables("population", level=2, years=2024)
    client.variable(72305)  # one variable's labels, unit and years

    # Territorial units, with TERYT codes.
    client.units(level=2)  # the 16 voivodeships
    client.units("011212000000")  # all units below a subregion, at every level
    client.search_units("Kraków", level=6)
    client.unit("011212001011")

    # One variable for every voivodeship, 2015 to 2024 (tidy).
    pop = client.data_by_variable(72305, unit_level=2, years="2015-2024")

    # The same, one row per voivodeship and one column per year.
    client.data_by_variable(72305, unit_level=2, years="2015-2024", wide=True)

    # Only the powiats of one voivodeship.
    client.data_by_variable(72305, unit_level=5, unit_parent_id="011200000000")

    # Several variables for one unit, one column per variable.
    client.data_by_unit("011212000000", [72305, 60559], years=[2023, 2024], wide=True)

    # The small dictionaries.
    client.levels(), client.attributes(), client.measures()
    client.aggregates(), client.years()
```

What the options mean:

- `years` accepts one year (`2024`), a list (`[2020, 2024]`), a
  comma-separated string (`"2020,2024"`) or a range (`"2015-2024"`, both ends
  included). `None` (the default) asks for every year; an empty selection
  (`[]` or `""`) is an error.
- `unit_level` is the territorial level: `0` Poland, `1` macroregions, `2`
  voivodeships, `3` regions, `4` subregions, `5` powiats, `6` gminas (read
  [Gminas and their parts](#gminas-and-their-parts) before you add them up).
  With `None` (the default) the BDL returns every level, from Poland to the
  gminas, in one frame.
- Unit ids are the BDL's 12-digit ids (`011200000000` is Małopolskie). Keep
  them as text: the leading zero matters.
- `mask_missing=True` (the default) turns the values flagged as not available,
  confidential or not yet published into `NaN` (see
  [Attribute flags](#attribute-flags)); `mask_missing=False` keeps the API's
  placeholder (usually 0).
- `lang` selects the language of names and labels, `"en"` (default) or
  `"pl"`. The level names are always Polish. Unit names are Polish too, but
  with `"en"` the BDL translates some words in them: unit `011212001064` is
  `Nowy Wiśnicz - urban area` in English and `Nowy Wiśnicz - miasto` in
  Polish. Join files on `unit_id`, not on `unit_name`.

## Tidy output

`data_by_variable()` and `data_by_unit()` return one row per variable, unit
and year:

| Column | Content |
|---|---|
| `date` | `datetime64[ns]`: 1 January of the year |
| `variable_id` | The BDL variable id (string) |
| `unit_id` | The 12-digit BDL unit id (string) |
| `unit_name` | The unit's name, as the BDL spells it (`MAŁOPOLSKIE`, `SUBREGION KRAKOWSKI`) |
| `teryt` | The TERYT code: 2 digits for a voivodeship, 4 for a powiat, 7 for a gmina; `<NA>` for Poland, macroregions, regions and subregions |
| `attr_id` | The BDL attribute flag (`attrId`, string) |
| `attr_symbol` | Its symbol (`x`, `n`, `s`, `M`, ...); `<NA>` for a plain value |
| `value` | `float64`; `NaN` where the data are not available |
| `unit` | The unit of measurement (`person`, `pcs`, ...) |

Rows are sorted by variable, unit, then date. `wide=True` gives, for
`data_by_variable`, one row per unit (`unit_id`, `unit_name`, `teryt`) and one
column per year; for `data_by_unit`, `date` and one column per variable id.
The BDL leaves a variable it does not know out of a `data_by_unit` answer
without an error, so a `UserWarning` names the variables that have no row in
it: one warning per call, with the first ten ids and the number of the others.
A variable that only has no data for the unit or the years is named too.
`warnings.filterwarnings("ignore", message="No data came back")` switches it
off. `data_by_variable` raises `NotFoundError` for an unknown id.
`as_polars=True` returns a `polars.DataFrame` (install the `polars` extra:
`pip install "gus-bdl-client[polars]"`).

The list methods (`subjects`, `variables`, `units`, the dictionaries) return
the API's fields as snake_case columns, lists as comma-separated text.
Variables get a `name` (their labels `n1` to `n5` joined with `" | "`), units a
`teryt`.

### TERYT codes

The 12-digit BDL id is built from the macroregion (2 digits), voivodeship (2),
region (1), subregion (2), powiat (2), gmina (2) and gmina type (1). The
voivodeship, powiat, gmina and type digits are the TERYT code, so
`011212001011` (Bochnia, an urban gmina) is TERYT `1201011` and
`011200000000` (Małopolskie) is `12`. `gusbdl.teryt_code(unit_id)` does the
conversion.

### Gminas and their parts

Level 6 holds more than the whole gminas. The BDL returns an urban-rural gmina
three times: whole (its `unit_id` ends in `3`), its urban part (`4`) and its
rural part (`5`). A sum or a mean over the level counts the people of these
gminas twice. The client passes on every row; to count everybody once, keep
the whole gminas, urban (`1`), rural (`2`) and urban-rural (`3`), as the BDL's
own totals do:

```python
units = client.data_by_variable(72305, unit_level=6, years=2024)
gminas = units[units["unit_id"].str[-1].isin(["1", "2", "3"])]
gminas["value"].sum()
```

For the subregion Krakowski (ids beginning with `0112120`) in 2024, all the
rows add up to 1,130,164 people and the whole gminas to 774,757, which is the
BDL's own figure for the subregion.

The filter is for level 6 only: the ids of the levels above end in `0`, and
their units are not split this way. A city with powiat status comes once at each
level: Kraków, 809,168 people in 2024, is `011212161000` among the powiats and
`011212161011` among the gminas. In a frame of all levels (`unit_level=None`)
the filter leaves the whole gminas; never add up units of different levels.

For urban against rural areas, compare the ids ending in `1` or `4` with those
ending in `2` or `5`. `client.units(level=6)` lists the same parts; there the
column is called `id`.

A gmina that changed its type has a new id from that year on, and the old id
keeps the years before: Koszyce is `011212014022` until 2018 and
`011212014023` from 2019. Population for every year therefore has 4,180 units
at this level, and about 3,900 for 2024 alone.

### Attribute flags

Every BDL value comes with an attribute (`attrId`) that qualifies it.
`gusbdl.ATTRIBUTES` holds the table as of 11 December 2026 (symbol and a
shortened description); `client.attributes()` fetches the current one. The
flags `4` and `91` (`x`: not available or confidential), `14` (`X`), `15`
(`-`: no information) and `50` (`n`: not yet available) carry a placeholder
value, usually 0, not a number: they are in `gusbdl.MISSING_ATTRIBUTES` and
become `NaN` unless `mask_missing=False`. Other flags, such as `9` (`s`,
preliminary estimate) or `11` (`M`, methodological change), qualify a real
value, which is kept.

## Request limits and the API key

The BDL publishes these limits per user, on its
[API page](https://api.stat.gov.pl/Home/BdlApi?lang=en) and in its methods
description (both read 11 December 2026):

| Period | Anonymous | With an API key |
|---|---|---|
| 1 second | 5 | 10 |
| 15 minutes | 100 | 500 |
| 12 hours | 1,000 | 5,000 |
| 7 days | 10,000 | 50,000 |

This client never goes faster. Anonymously it sends one request every 9 s
(100 per 15 minutes) and stops after 1,000 in any 24 hours
(`gusbdl.ANONYMOUS_LIMIT`), which keeps every 12-hour and 7-day window within
its limit; with a key, one every 1.8 s and 5,000 per 24 hours
(`gusbdl.REGISTERED_LIMIT`). The daily count is kept in
`~/.cache/wrapkit/rate_limits`; when it is used up the client raises
`wrapkit.http.QuotaExhausted` without sending anything. Every request waits
its turn, page requests included; cache hits do not. All clients in one Python
process share the budget; separate processes share only the daily count.

The quota is counted by the BDL per address for anonymous users, so other
programs on the same network count too. When the BDL says a quota is used up
(HTTP 429, with a wait that can be hours), the client raises
`gusbdl.QuotaExceededError` with the wait in `.retry_after`, and does not
retry. Other failures (HTTP 5xx, dropped connections) are retried up to four
times with a growing pause.

A free key raises the limits. Register on the
[BDL API page](https://api.stat.gov.pl/Home/BdlApi?lang=en) and put the key in
the environment; the client sends it as the `X-ClientId` header, and never
logs or caches it:

```bash
export GUS_BDL_CLIENT_ID=...   # PowerShell: $env:GUS_BDL_CLIENT_ID = "..."
```

```python
BDLClient()  # reads GUS_BDL_CLIENT_ID
BDLClient(client_id="...")  # or pass it
BDLClient(requests_per_second=0.05)  # slower than the limit is fine
```

How many requests a call takes: every list and data request asks for pages of
100 records (the API's maximum). Population (`72305`) at level 6 takes about 40
requests for one year and 42 for every year (some six minutes anonymously);
for the 16 voivodeships, one.
The first data call of a client also fetches the list of units of measurement
(one request). `subject_tree` takes one request per subject with children:
start it from a category, not from the top.

## Cache

There is no cache by default: every call asks the API. To keep answers on
disk for a day, pass a folder with `cache_dir="..."` (CLI `--cache-dir`), or
`cache_dir=wrapkit.cache.DEFAULT_CACHE_DIR` for `~/.cache/gusbdl`. Only
successful answers are stored, unaltered, and never the API key.

## Command line

The CLI is generated from the library with
[python-fire](https://github.com/google/python-fire). Run `gus-bdl --help` to
see every subcommand (`python -m gusbdl` works too; inside a uv project,
prefix with `uv run`). Output is CSV on stdout; `--output FILE` writes CSV,
Excel (`.xlsx`), Parquet or JSON instead (a bare file name goes into
`outputs/`).

```bash
# The subject tree and variables
gus-bdl subjects
gus-bdl subjects --parent-id K3
gus-bdl subject-tree --subject-id K3 --max-depth 2
gus-bdl search-variables population --level 2 --years 2024

# Units, with TERYT codes
gus-bdl units --level 2
gus-bdl search-units Kraków --level 6

# Data
gus-bdl data-by-variable 72305 --unit-level 2 --years 2015-2024
gus-bdl data-by-variable 72305 --unit-level 2 --years 2015-2024 --wide --output pop.xlsx
gus-bdl data-by-unit 011212000000 72305 60559 --years 2023,2024

# Dictionaries
gus-bdl levels
gus-bdl attributes

# Polish labels, progress on stderr and a full debug log
gus-bdl --lang pl search-subjects ludność --log-level info --log-file bdl.log
```

An unknown id, a used-up quota, an API error or an invalid argument prints a
one-line `Error: ...` message and exits with status 1; the traceback goes to
the log.

## Logging

The library logs to the `gusbdl` logger and stays silent until you attach a
handler: each request (path, query, HTTP status and time), cache hits and the
pages fetched at `DEBUG`, one summary per data call at `INFO`. The API key is
masked in every record.

```python
import logging

logging.basicConfig(format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.getLogger("gusbdl").setLevel(logging.INFO)
```

## Errors

Every package error derives from `gusbdl.BDLError`:

- `gusbdl.NotFoundError` (a `BDLHTTPError`): an unknown subject, variable or
  unit (HTTP 404).
- `gusbdl.BDLHTTPError`: any other refused request, with `status_code`, `url`,
  the API's message in `detail` and its numeric `error_code`.
- `gusbdl.QuotaExceededError`: a used-up quota (HTTP 429), with
  `retry_after` in seconds.
- `gusbdl.BlockedError`: an HTML page instead of JSON (a bot challenge, a
  block or maintenance). The client never tries to get past it.

## Documentation

A Sphinx site (installation, usage guide, API reference, glossary and
changelog) lives in `docs/`. Build it with
`uv run --group docs sphinx-build docs docs/_build/html`, then open
`docs/_build/html/index.html`. CI builds it on every push and pull request,
with warnings as errors and publishes it to
<https://hmorao95.github.io/gus-bdl-client/> from `main`.

## Development

See AGENTS.md for the conventions and the full quality gate, which CI runs on
every push and pull request:

```bash
uv sync                                                 # .venv with the dev + typing groups
uv run ruff check .                                     # lint
uv run ruff format --check .                            # formatting
uv run codespell src tests docs README.md CHANGELOG.md  # spelling
uv run deptry src                                       # dependency hygiene
uv run interrogate -c pyproject.toml src tests          # docstring coverage >= 95%
uv run mypy                                             # strict type checking
uv run ty check                                         # second type checker
uv run pytest                                           # tests + coverage >= 95%
uv run --group docs sphinx-build -W -b html docs docs/_build/html  # docs site
```

The tests never touch the network: they stub HTTP with
[`responses`](https://github.com/getsentry/responses) and serve small real
answers recorded from the API, plus a few synthetic ones (`tests/fixtures`,
see its `NOTICE.md`). One live smoke test runs only on request:
`uv run pytest -m live` (two requests).

In a clone, `uv sync` uses Python 3.12, set in `.python-version`.

## Citation

If you use this package, please cite it (see CITATION.cff):

> Morão, H. (2026). *gus-bdl-client* (version 0.2.1). https://github.com/hmorao95/gus-bdl-client

Please also credit the underlying data source, Statistics Poland.

## Data and terms

The MIT License covers this code only, not the data. The data come from the
Local Data Bank of Statistics Poland (GUS). The BDL API page
(<https://api.stat.gov.pl/Home/BdlApi?lang=en>, read 11 December 2026) makes
the data available under the
[Creative Commons Attribution 4.0 International licence (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/),
and the Statistics Poland copyright notice (<https://stat.gov.pl/en/copyright/>)
allows reuse provided the source is given. The API's regulations (in its
[methods description](https://api.stat.gov.pl/Content/files/bdl/Methods_Description_API_BDL_v1.pdf))
make access free of charge and prohibit actions that could overload the
service, which is why this client keeps to the published limits.

Credit the data, for example: "Source: Statistics Poland, Local Data Bank
(BDL), https://bdl.stat.gov.pl, CC BY 4.0", with the date you retrieved them,
and say if you changed them. The package ships no data; the test fixtures are
a few small real answers and some synthetic ones, kept for the tests and left
out of the published package. Not affiliated with or endorsed by Statistics
Poland.
