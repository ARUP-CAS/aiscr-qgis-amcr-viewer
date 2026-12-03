# Tasks

## 1. Parsing both formats in the plugin

- [x] 1.1 Add `amcr` to `NS` and the helpers `_parse_dc(metadata)` /
  `_parse_amcr(metadata)` in `amcr_viewer/amcr_codelists.py` per design.md
  (mapping table; direct-child lookups on the entity). Move the
  `okres` / `katastr` / `pristupnost` special cases after the extraction so
  both paths share them. Verify with `python3 tests/check_sources.py`,
  `flake8 --isolated amcr_viewer/` and `ruff check .`
- [x] 1.2 Use the helpers in `fetch_set` (DC first, AMCR otherwise, skip
  unreadable records) and log once per set how many records came in the
  AMCR format. Verify by code review: the request parameters are unchanged
  (`metadataPrefix=oai_dc`)
- [x] 1.3 Live check: run `fetch_set` for every OAI set while the server
  fault lasts, and compare the rows to the committed `heslar.csv` by
  category (same codes; differences only from real codelist changes).
  Verify the diff summary is recorded in the PR

## 2. Tests

- [x] 2.1 Extend `tests/smoke_test.py` with offline XML snippets: DC
  record, AMCR `heslo`, `heslo:pristupnost` (with and without a one-letter
  `zkratka`), `ruian_kraj`, `ruian_okres`, `ruian_katastr`, `organizace`,
  and an unknown payload. Verify the smoke test passes in `qgis/qgis:ltr`
  and `qgis/qgis:stable`
- [x] 2.2 Update `check_oai_sets` in `tests/api_contract.py`: DC → OK,
  readable AMCR → DRIFT ("server returns oai_amcr on oai_dc"), neither →
  FAIL. Verify with
  `uv run -q --no-project --with requests==2.34.2 python tests/api_contract.py`
  (expect DRIFT for the oai checks while the fault lasts, and exit code per
  the DRIFT rules)
- [x] 2.3 Run `tests/api_plugin_live.py` in `qgis/qgis:ltr`; verify every
  `fetch_set` check is OK

## 3. Release preparation and verification

- [x] 3.1 Bump the version (patch) in `amcr_viewer/metadata.txt` and
  `CITATION.cff`. Add a changelog entry with the date from
  `python -c "import datetime; print(datetime.date.today().isoformat())"`.
  Verify both files show the same version
- [x] 3.2 Run the full local check set from `AGENTS.md` (check_sources,
  bandit, detect-secrets `--all-files`, flake8 `--isolated`, ruff,
  pyqgis4-checker log empty, smoke test ltr + stable); verify all clean
- [x] 3.3 Manual test in QGIS: refresh the codelists; verify there is no
  warning about sets that failed to download, the log reports the AMCR
  format, and the filters in the dialog offer the same values as before
  (done 2026-12-03 in QGIS 3.44.16 and 4.2.3 with the ZIP from PR #97:
  all 17 OAI sets in AMCR format, no warning; the downloaded rows match
  `heslar.csv` exactly, see 1.3)
