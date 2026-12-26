# Usage guide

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
