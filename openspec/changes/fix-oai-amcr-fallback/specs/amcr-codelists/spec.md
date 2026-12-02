# Spec Delta

## Purpose

Keeps the codelist refresh from the AMČR OAI endpoint working whether the
server sends records as Dublin Core (`oai_dc`) or in the native AMČR format
(`oai_amcr`).

## ADDED Requirements

### Requirement: Codelist records are read in either metadata format
When refreshing codelists from the AMČR OAI endpoint, the plugin SHALL read
each record from its `oai_dc` payload when present, and otherwise from its
`oai_amcr` (`amcr:amcr`) payload. Both formats SHALL yield the same code and
name for the same record.

#### Scenario: Server sends Dublin Core
- **WHEN** a codelist set is requested with `metadataPrefix=oai_dc` and the records contain `oai_dc:dc`
- **THEN** the codelist rows are the same as before this change

#### Scenario: Server sends the AMČR format on an oai_dc request
- **WHEN** a codelist set is requested with `metadataPrefix=oai_dc` and the records contain `amcr:amcr` instead
- **THEN** the codelist rows are filled from the `amcr:*` elements and match the rows the Dublin Core format would give

#### Scenario: Paged set in the AMČR format
- **WHEN** a set in the AMČR format spans several pages (`resumptionToken`)
- **THEN** records from all pages are read

### Requirement: The download size of codelists does not grow
The plugin SHALL keep requesting codelists with `metadataPrefix=oai_dc` and
SHALL NOT request `oai_amcr` on its own, because the AMČR format includes
geometry the plugin does not use.

#### Scenario: Normal refresh
- **WHEN** the user refreshes the codelists
- **THEN** every OAI request uses `metadataPrefix=oai_dc` or a `resumptionToken`

### Requirement: Unreadable records do not empty a codelist
A record in neither format, or without the fields its codelist needs, SHALL
be skipped. If a whole set yields no rows, the plugin SHALL keep the
previous rows of that codelist and warn the user, as before this change.

#### Scenario: Unknown payload
- **WHEN** every record of a set has a payload in an unknown format
- **THEN** the set keeps its previous rows and the user is warned that it could not be refreshed

#### Scenario: Missing one-letter access code
- **WHEN** a `pristupnost` record in the AMČR format has no one-letter `amcr:zkratka`
- **THEN** that record is skipped and no row with an empty or "None" code is written

### Requirement: The API monitor separates a format switch from a breakage
The daily API contract check SHALL report an `oai_dc` request answered with
readable `amcr:*` records as DRIFT, and records in neither readable format
as FAIL.

#### Scenario: Server returns oai_amcr on oai_dc
- **WHEN** the contract check requests a set with `metadataPrefix=oai_dc` and receives `amcr:amcr` records with the fields the plugin reads
- **THEN** the check for that set is DRIFT, not FAIL

#### Scenario: Unreadable records
- **WHEN** the records contain neither `oai_dc:dc` with `dc:identifier` nor a readable `amcr:amcr` entity
- **THEN** the check for that set is FAIL
