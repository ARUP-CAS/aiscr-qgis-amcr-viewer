# Proposal

## Why

The AMČR OAI endpoint (`https://api.aiscr.cz/2.2/oai`) answers
`ListRecords&metadataPrefix=oai_dc` with records in the native
`oai_amcr` format (`<amcr:amcr>`) instead of Dublin Core (`<oai_dc:dc>`),
although `ListMetadataFormats` still advertises `oai_dc`. The plugin only
reads `oai_dc:dc`, so every one of the 17 OAI codelists comes back empty.
`download_heslare` then keeps the previous rows from `heslar.csv` and warns,
so the plugin keeps working, but users can no longer refresh the codelists.

The same server fault happened between 2026-10-02 and 2026-10-18
(issue #89, fixed on the server without a plugin change) and has been back
since 2026-11-30 with digiarchiv `v4.1.1-0-g167952b9` (issue #96). Each
time the plugin depends on the server being fixed.

## What Changes

- `fetch_set` in `amcr_viewer/amcr_codelists.py` keeps requesting
  `metadataPrefix=oai_dc` but reads each record in whichever format it
  arrives in: `oai_dc:dc` as today, otherwise the `amcr:*` payload of
  `oai_amcr`. Mapping of `amcr:*` elements to the `Kód` / `Název` columns
  is in design.md and gives the same values as the DC path (checked against
  the current `heslar.csv`).
- `tests/api_contract.py` (`check_oai_sets`) reports an `oai_dc` request
  answered with `amcr:*` records as **DRIFT** (the plugin copes), not
  **FAIL**. A record in neither format stays FAIL.
- `tests/smoke_test.py` gets offline cases for both formats.
- Version bump + changelog (`metadata.txt`, `CITATION.cff`).

What the user sees: refreshing the codelists works again while the server
fault lasts, and keeps working after it is fixed. The values in the
dialog filters do not change.

Out of scope:

- Requesting `oai_amcr` directly. `ruian_katastr` in `oai_amcr` contains
  boundary geometry (about 1.2 MB per page of 100, 131 pages, about
  160 MB in total), and the plugin needs only the name.
- Using the extra `amcr:*` data (English names, hierarchy, geometry).
- The digiarchiv sets (`vedouci`, `nalezce`), which do not use OAI.

## Capabilities

### New Capabilities

- `amcr-codelists`: downloading the codelists from the AMČR OAI endpoint
  and coping with both metadata formats.

### Modified Capabilities

<!-- none – openspec/specs/ is not maintained (change-tracked) -->

## Impact

- Code: `amcr_viewer/amcr_codelists.py` (`fetch_set`, `NS`);
  `tests/api_contract.py` (`check_oai_sets`, `NS`); `tests/smoke_test.py`.
- API: no new requests. It still uses `ListRecords` with
  `metadataPrefix=oai_dc` and `resumptionToken` paging. The change depends
  on the `oai_amcr` schema `https://api.aiscr.cz/schema/amcr/2.2/`.
- Other repositories: none.
- No new dependencies. The Qt5/Qt6 rules from `AGENTS.md` apply.
