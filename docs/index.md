# gus-bdl-client

A typed Python wrapper around the [API](https://api.stat.gov.pl/Home/BdlApi?lang=en)
of the Local Data Bank (BDL) of Statistics Poland (GUS).

It browses the subject tree, finds variables and territorial units, and
returns regional data as tidy [pandas](https://pandas.pydata.org/) DataFrames
(`date`, `variable_id`, `unit_id`, `unit_name`, `teryt`, `attr_id`,
`attr_symbol`, `value`, `unit`) or wide pivots, within the BDL's published
request limits, with a [python-fire](https://github.com/google/python-fire)
command line. Labels come in English or Polish. No API key is required; a free
one raises the limits.

```python
from gusbdl import BDLClient

with BDLClient() as client:
    client.search_variables("population", level=2, years=2024)
    client.data_by_variable(72305, unit_level=2, years="2020-2024", wide=True)
```

The import name is `gusbdl`; the distribution is `gus-bdl-client`.

```{toctree}
:maxdepth: 2
:caption: Guide

installation
usage
```

```{toctree}
:maxdepth: 2
:caption: Reference

api
glossary
changelog
```
