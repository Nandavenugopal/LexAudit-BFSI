# CFPB Data Source Verification Report

## Dataset summary

- Source archive: `cfpb_august_2026.zip`
- Source file: `CCDB_Export_21_August_2026.csv`
- Total records: 667,140
- Total columns: 16
- Prepared Parquet: `data\processed\cfpb_august_2026.parquet`

## Possible prediction target fields — review required

- `Consumer complaint narrative`
- `Company public response`
- `Company response to consumer`
- `Timely response?`

These are candidates based on column names only. They are not approved ML targets.

## Fields requiring leakage review

- `Date sent to company`
- `Company response to consumer`
- `Timely response?`

## Important modelling safeguards

- Do not interpret complaint volume as population-wide prevalence.
- Do not treat a complaint outcome as proof of a legal violation.
- Select a target only after inspecting its values and business meaning.
- Exclude information that would not be available at prediction time.
- Use chronological train, validation and test splits.
- Keep source records unchanged; use the Parquet file for analysis.
- This report profiles the downloaded archive; it does not establish that every historical CFPB complaint is represented.
