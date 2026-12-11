# Test fixtures

The files in this folder are used only by the offline test suite.

## Real answers

These are answers of the Local Data Bank (BDL) API of Statistics Poland,
`https://bdl.stat.gov.pl/api/v1`, recorded on 11 December 2026, in English
(`lang=en`), with small page sizes (3 to 5 records):

- `subjects_top_en.json`: `subjects?page-size=5`
- `variables_search_population_en.json`: `variables/search?name=population&page-size=3`
- `variable_72305_en.json`: `variables/72305`
- `units_level2_en.json`: `units?level=2&page-size=3`
- `data_by_variable_72305_level2_en.json`:
  `data/by-variable/72305?unit-level=2&year=2023&year=2024&page-size=3`
- `data_by_unit_011212000000_en.json`:
  `data/by-unit/011212000000?var-id=72305&var-id=60559&year=2023&year=2024`
- `levels.json`, `attributes_en.json`: the full lists
- `measures_en.json`: `measures`, cut to three of its 76 units of measurement
  (`totalRecords` left as served)
- `error_not_found.json` (HTTP 404), `error_page_size.json` (HTTP 412,
  `page-size=101`) and `error_quota.json` (HTTP 429)

Apart from that cut they are stored as served; the tests change some of them in memory (for
example, removing the `next` link of a page).

Source: Statistics Poland, Local Data Bank (BDL), <https://bdl.stat.gov.pl>.
The data are made available under the Creative Commons Attribution 4.0
International licence (CC BY 4.0,
<https://creativecommons.org/licenses/by/4.0/>), as stated on the BDL API page,
<https://api.stat.gov.pl/Home/BdlApi?lang=en>. Not affiliated with or endorsed
by Statistics Poland.

## Synthetic answers

The files named `synthetic_*.json` are made up for the tests, in the shapes
the API documents, because the matching requests could not be recorded on
that day (the API refused them with HTTP 429: the address's anonymous
12-hour quota was used up). Their values are not BDL data: the subjects,
units, aggregates and years in them are illustrative.
