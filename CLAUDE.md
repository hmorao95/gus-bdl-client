# CLAUDE.md

This project's agent instructions live in [AGENTS.md](AGENTS.md). Read and follow
them.

@AGENTS.md

Key reminders for this repo:

- Run the full quality gate before committing (see AGENTS.md): ruff,
  ruff-format, codespell, deptry, interrogate, mypy, ty, pytest (pytest also
  checks the version agrees across pyproject, CITATION and the README), and the
  docs build.
- Branch, open a PR, squash-merge when CI is green.
- Commit as the repository owner.
- Tests never hit the BDL API: stub HTTP with `responses`, serving the answers
  in `tests/fixtures`. The one live test is marked `live` and deselected.
- The optional API key comes from `GUS_BDL_CLIENT_ID` only. Never commit,
  log or cache it.
- Keep the throttle at the BDL's published limits (`ANONYMOUS_LIMIT`,
  `REGISTERED_LIMIT`); never retry HTTP 429 and never work around an HTML
  challenge page.
- Releases bump the version in `pyproject.toml`, `CITATION.cff`,
  `src/gusbdl/__init__.py`, the README citation and `uv.lock` together.
- Citation and data terms: keep `CITATION.cff`, the README citation and the
  README "Data and terms" section up to date; the data are CC BY 4.0, credit
  Statistics Poland.
