# Installation

Requires Python 3.12 or newer.

```bash
uv add gus-bdl-client
# or
pip install gus-bdl-client
```

To work on the package itself, clone it and let uv create the environment:

```bash
git clone https://github.com/hmorao95/gus-bdl-client.git
cd gus-bdl-client
uv sync
uv run gus-bdl levels
```

## Optional extras

`as_polars=True` needs [polars](https://pola.rs/), an optional extra:

```bash
uv add "gus-bdl-client[polars]"
# or
pip install "gus-bdl-client[polars]"
```

`pyarrow` (Parquet export) is a regular dependency; Excel export uses
`openpyxl`, which comes with `wrapkit`.

## API key (optional)

The BDL API works without a key, within the anonymous limits. A free key,
from the [BDL API page](https://api.stat.gov.pl/Home/BdlApi?lang=en), raises
them; put it in the `GUS_BDL_CLIENT_ID` environment variable. The test suite
needs no key.

## Building these docs

```bash
uv run --group docs sphinx-build docs docs/_build/html
```

Then open `docs/_build/html/index.html`.
