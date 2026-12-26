# Glossary

```{glossary}
BDL
  Bank Danych Lokalnych, the Local Data Bank of Statistics Poland (GUS): the
  largest Polish database of regional statistics, from 1995.

subject
  A node of the BDL's thematic tree: a category (`K3`), a group (`G7`) or a
  subgroup (`P2137`). Subgroups hold the variables. See
  {py:meth}`~gusbdl.BDLClient.subjects` and
  {py:meth}`~gusbdl.BDLClient.subject_tree`.

variable
  One statistical characteristic with its dimension labels (`n1` to `n5`), a
  unit of measurement, a level and the years it has data for, such as `72305`
  (population, total). See {py:meth}`~gusbdl.BDLClient.search_variables`.

territorial unit
  Poland, a macroregion, voivodeship, region, subregion, powiat or gmina,
  identified by a 12-digit BDL id. See {py:meth}`~gusbdl.BDLClient.units`.

level
  The territorial level of a unit or of the data: `0` Poland, `1`
  macroregions, `2` voivodeships, `3` regions, `4` subregions, `5` powiats,
  `6` gminas, with the urban and the rural part of each urban-rural gmina as
  units of their own.

TERYT
  The official register of Poland's territorial division: 2 digits for a
  voivodeship, 4 for a powiat, 7 for a gmina (with the gmina type). See
  {py:func}`~gusbdl.teryt_code`.

attribute
  The flag (`attrId`) that qualifies each BDL value: a plain value,
  preliminary, confidential, not yet available, a methodological change and so
  on. See {py:data}`~gusbdl.codes.ATTRIBUTES`.

aggregate
  An aggregation level of the data, such as all gminas or urban gminas only
  (`aggregate_id`). See {py:meth}`~gusbdl.BDLClient.aggregates`.

X-ClientId
  The HTTP header that carries the optional, free BDL API key, read from
  `GUS_BDL_CLIENT_ID`.
```
