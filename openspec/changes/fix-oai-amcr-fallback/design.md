# Design

## Context

- `fetch_set` requests `ListRecords&metadataPrefix=oai_dc&set=<set>`,
  follows `resumptionToken`, and for each `oai:record` reads
  `.//oai_dc:dc`. Records without it are skipped silently.
- Server behaviour, verified 2026-12-02 against the live API, digiarchiv
  `v4.1.1-0-g167952b9`:
  - `ListMetadataFormats` → `oai_dc`, `oai_amcr`.
  - `metadataPrefix=oai_dc` and `metadataPrefix=oai_amcr` return the same
    `<amcr:amcr>` payload (namespace `https://api.aiscr.cz/schema/amcr/2.2/`).
    Paging and record counts are unaffected, e.g. `ruian_kraj` 14,
    `ruian_okres` 77, `organizace` 100 + token (201).
  - `GetRecord` behaves the same way.
- `amcr:amcr` wraps exactly one entity element, whose name depends on the
  set: `amcr:heslo`, `amcr:ruian_kraj`, `amcr:ruian_okres`,
  `amcr:ruian_katastr`, `amcr:organizace`.
- `download_heslare` already keeps the previous rows of a set that comes
  back empty and reports it in `failed`. This stays unchanged.

## Goals / Non-Goals

**Goals:**
- The same `Kód` / `Název` rows for every set, whichever format the server
  sends.
- The contract monitor can tell "server switched format, plugin copes"
  (DRIFT) apart from "plugin breaks" (FAIL).

**Non-Goals:**
- Switching the request to `oai_amcr` (see Decisions 1).
- Reading any `amcr:*` field beyond those the CSV needs.

## Decisions

1. **Keep requesting `oai_dc`, parse both formats per record.**
   *Alternative:* request `oai_amcr` only. Simpler parser, but
   `ruian_katastr` carries GML and WKT boundaries, measured at 1.2 MB per
   100 records, about 160 MB for 13 091 records. Refreshing the codelists
   would get several minutes slower for no benefit. Rejected.
   *Alternative:* try `oai_dc` and repeat the whole set with `oai_amcr` when
   it comes back empty. This doubles the requests during a fault and gains
   nothing, because the server already sends `amcr:*` on `oai_dc`. Rejected.
2. **Mapping of the `amcr:*` entity** (`E` = the single child of
   `amcr:amcr`; all lookups are direct children of `E`):

   | set / internal name | `Kód` | `Název` |
   |---|---|---|
   | `heslo:*` | `amcr:ident_cely` | `amcr:heslo` |
   | `heslo:pristupnost` | `amcr:zkratka` (one letter, otherwise skip) | `amcr:heslo` |
   | `ruian_kraj` | `amcr:kod` | `amcr:nazev` |
   | `ruian_okres`, `ruian_katastr` | `amcr:nazev` (as today) | `amcr:nazev` |
   | `organizace` | `amcr:ident_cely` | `amcr:nazev` |

   The `okres` / `katastr` / `pristupnost` special cases stay in one place
   after the format-specific extraction, so both paths share them.
   Note that `amcr:heslo` is both the entity element and its child with the
   value, so the lookup must be `E.find('amcr:heslo')` on the entity, not
   `.//amcr:heslo` from the record.
3. **Unknown entity or missing key fields → skip the record** and count it.
   If a set yields no rows, `download_heslare` already keeps the old rows
   and warns. Records whose header has `status="deleted"` carry no
   metadata. They are skipped without being counted, as before. Log once per set, not per record, how many records were read
   in the `amcr` format, so the fault is visible in the QGIS log.
4. **Contract test:** for each record, `oai_dc:dc` + `dc:identifier` → DC.
   Otherwise an `amcr:amcr` child with the mapped key fields → AMCR.
   Anything else → FAIL. Any AMCR record on an `oai_dc` request → DRIFT
   with the message "server returns oai_amcr on oai_dc".
5. **Pure-Python parsing helpers** (`_parse_dc(metadata)`,
   `_parse_amcr(metadata)` returning `(kod, nazev)` or `None`) so the smoke
   test can feed XML snippets without the network or QGIS UI.

## Risks / Trade-offs

- [`oai_amcr` schema changes] → the AMCR path yields nothing. The old rows
  are kept, and the monitor reports FAIL the next day.
- [Fault plus a future server fix] → both paths stay in place, no switch
  back is needed.
- [The two formats disagree on a value] → we checked against the current
  `heslar.csv` for heslo, kraj, okres, katastr, organizace and pristupnost.
  Task 1.3 checks it again with a full refresh compared to the CSV.

## Verification

- Smoke test (ltr + stable) with DC and AMCR snippets for each entity type.
- `tests/api_contract.py` against the live API: DRIFT (not FAIL) while the
  fault lasts.
- `tests/api_plugin_live.py`: `fetch_set` returns at least as many items
  as the current CSV for every OAI set.
- A full refresh in QGIS, and a diff of the new `heslar.csv` against the
  committed one.

## Migration Plan

Plain plugin update. No settings or data migration. Rollback is the
previous release.
