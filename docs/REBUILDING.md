# Rebuilding the National Venturing Dashboard

This repository contains the application, extraction logic, workbook contract, and automation needed to reconstruct the dashboard from a compatible Excel workbook. The reconstruction materials do not contain the source Excel workbook, credentials, contact fields, or private source rows. The public deployment still contains the generated dashboard snapshot required to operate the live site.

The deployed site reads the generated `data/dashboard-data.json` file at runtime. `data/crews.csv` is the matching flat export. Both are produced by `scripts/refresh_data.py`; neither is read directly from Excel by the browser.

## Requirements

- Python 3.9 or newer
- `openpyxl` 3.1 or newer
- A workbook following the contract below
- Any static HTTP server for local use
- Git and GitHub credentials only when publishing

Install the Python dependency:

```bash
python3 -m pip install -r requirements.txt
```

The dashboard itself is plain HTML, CSS, and JavaScript. It has no Node.js dependency, bundler, database, or external JavaScript library.

## Workbook contract

The workbook must contain worksheets named exactly `Dashboard`, `Crews`, `UnitMetric`, `Primary_Youth`, and `Renewal`. Header matching is exact and case-sensitive. Extra worksheets and extra columns are allowed and ignored.

Use `templates/Venturing-workbook-template.xlsx` as a data-free starting point. The same contract is available to programs in `schema/workbook-schema.json`.

### Dashboard worksheet

`Dashboard!B2` must contain a real Excel date representing the snapshot date. Text that merely looks like a date is rejected.

### Crews worksheet

Row 1 must contain these headers. Each later row represents one crew.

| Excel header | Required value | Output field | Meaning |
| --- | --- | --- | --- |
| `Unit_ID` | Yes; unique and nonblank | `unitId` | Stable join key and record identifier |
| `CST` | Yes | `cst` | Council Service Territory identifier |
| `Council` | Yes | `council` | Council name |
| `District` | May be blank | `district` | District name |
| `Crew` | Yes | `crewNumber` | Crew number, preserved as an identifier |
| `Renewal` | May be blank | `renewalDate` | Unit renewal date |
| `Total Youth` | May be blank | `youth` | Current youth registrations |
| `Total Adults` | May be blank | `adults` | Current adult registrations |
| `Crew Name` | May be blank | `crewName` | Crew display name |
| `Primary Youth` | May be blank | `primaryYouth` | Current primary youth registrations |
| `Primary YOY` | May be blank | `primaryYoY` | Primary-youth change from the comparison year |
| `Primary to YE` | May be blank | `primaryToYearEnd` | Primary-youth change to year end supplied by the workbook |
| `Unit Metric` | May be blank | `unitMetric` | Workbook unit score; falls back to `UnitMetric.UnitMetric` |
| `Renewal Status` | May be blank | `renewalWorkflow` | Renewal workflow text; blank stays `null` and is displayed as `Status not supplied` |
| `Coming` | Required production column; values are blank or `Coming` | `comingSoonUnitIds` | Snapshot-level list of Unit IDs flagged Coming Soon. Saved formula results must be usable; missing caches stop the build. |

Rows with a blank `Unit_ID` are skipped. Duplicate `Unit_ID` values stop the build.

### UnitMetric worksheet

Row 1 must contain these headers. Each later row supplies health signals for one crew.

| Excel header | Required value | Output field | Meaning |
| --- | --- | --- | --- |
| `UnitID` | Yes; unique and nonblank | Join key only | Joins to `Crews.Unit_ID` |
| `UnitMetric` | May be blank | `unitMetric` fallback | Unit score when the Crews value is unavailable |
| `Size` | `Yes`, `No`, or blank | `sizeHealthy` | `Yes` becomes true; blank stays unavailable; `No` becomes false |
| `Growth` | `Yes`, `No`, or blank | `growthHealthy` | Growth health signal |
| `Youth Leadership` | `Yes`, `No`, or blank | `leadershipHealthy` | Youth-leadership health signal |
| `Outdoor` | `Yes`, `No`, or blank | `outdoorHealthy` | Outdoor-program health signal |
| `Trained` | Required column; `Yes`, `No`, or blank | `trained` | Saved overall training indicator; do not infer from individual leader flags |
| `UL Trained` | `Yes`, `No`, or blank | `unitLeaderTrained` | Unit leader training signal |
| `CC Trained` | `Yes`, `No`, or blank | `committeeChairTrained` | Committee chair training signal |
| `Officers Trained` | Saved Excel date or blank | `officersTrained` | ISO date or null; existing technical output key retained |
| `Retention` | Finite saved number or blank | `retentionHealthy` | Raw numeric source value or null; legacy key does not imply health or a defined annual cohort measure |

The extractor performs a left join from `Crews` to `UnitMetric` after converting both identifiers to trimmed strings. An unmatched crew remains in the dashboard and its joined signals stay unavailable. Duplicate `UnitMetric.UnitID` values stop the build.

## Normalization and missing values

- Leading and trailing whitespace is removed, and internal whitespace runs are collapsed.
- Real Excel dates are serialized as `YYYY-MM-DD`.
- Numeric fields remain numeric. A nonnumeric or blank numeric cell becomes `null`, except where the application deliberately sums available counts.
- `Yes` matching is case-insensitive. A blank Excel cell becomes `null`; `No` becomes `false`. Unsupported strings, numbers, dates and Booleans in indicator columns stop the build.
- Missing measurements remain unavailable in labels, rates, and averages. They are not converted to a healthy result.
- `unitId`, `cst`, and `crewNumber` are serialized as strings so identifiers are not reformatted by the browser.

## Derived dashboard measures

National and CST membership cards use reconciled report totals. Council, search, score and quick filters use explicitly labeled crew-linked totals; health views and diagnostics always use crew-linked records.

### Unit Metric bands

- Strong: score at least 4
- Watch: score at least 2 and below 4
- Risk: score below 2
- Unavailable: no numeric score

### Training status and coverage

- Overall training status uses saved `UnitMetric.Trained`: Yes is Complete, `No` is Gap, and blank/unmatched is Unavailable. Individual UL/CC flags remain separate detail fields; they may disagree with the overall indicator.
- Crews marked trained: count of `Trained = Yes` divided by **all active crews in view**, displayed to one decimal place with numerator and denominator. Coming Soon crews are excluded. With no crews, the rate is unavailable. Blanks remain null/unconfirmed, not evidence of being untrained.
- The Training not confirmed filter includes crews whose overall indicator is not Yes. Metric / 5 follows the saved Unit Metric, without recomputing a score from available flags.

### Renewal horizon

The renewal date is compared with `Dashboard!B2`.

- Past: renewal date precedes the snapshot date
- Next 120: renewal date is from the snapshot date through 120 days later
- Later: renewal date is more than 120 days later
- Unavailable: no usable renewal date

### Source metric progress

The board column **Metric / 5** is `sum(available unitMetric) / (5 * number of available scores) * 100`, displayed to one decimal place. Its tooltip discloses available-score coverage. With no scores it is unavailable, not zero. Each saved score already represents the five source indicators; no sixth signal is added and blank component flags do not shrink the five-point denominator. Individual blank flags still remain null/unconfirmed.

### Source values and compatibility

Contract version 4 (also in JSON meta) corrects two export value types while retaining the existing technical keys: `officersTrained` now holds the saved officer training date as YYYY-MM-DD or null; `retentionHealthy` now holds the raw numeric Retention value or null. Neither is Boolean and neither supports a health classification. Negative, zero and greater-than-one numeric values are preserved. Invalid supplied dates/numeric types stop the build rather than becoming false. The source Retention cohort, interval, eligibility and denominator are not established, so the detail label is **Source continuation value (Retention)** without a percent or annual-retention interpretation. No threshold is inferred from the officer date; Youth Leadership remains its separate saved Yes/blank flag.

### Other summaries

- Total crews is the number of filtered records after removing crews with the workbook's `Coming` flag. The same population is used for navigation counts, health views, and diagnostics. The Coming Soon list is nationwide and stays visible across filters when the workbook has flags.
- The CSV and JSON `crews` array still contain all source crew rows. In the JSON metadata, `rowCount` counts all rows, and `activeCrewCount` and `comingSoonCount` reconcile to that total.
- For National/CST membership cards, total youth comes from UnitMetric[Total Youth], adults from Renewal[Total Adults], and primary youth/current comparison from all Primary_Youth[Youth]/[Last_Yr] records. The exact comparison date is Dashboard!F2. Counts, each CST, and national sums must match saved Dashboard B:G values. Missing numeric source measurements are excluded from sums and counted in coverage.
- For council/search/health filters, membership cards sum the selected crew rows and show an incomplete-coverage warning. The preserved technical field primaryYoY is displayed as change versus the exact saved comparison date, not an assumed annual comparison.
- Average Unit Metric is the unweighted mean of available Unit Metric values.
- Growth marked Yes filters the saved UnitMetric.Growth flag. The separate primary-youth change chart uses saved primaryYoY and includes an Unavailable bucket; these are different measures.
- Blank Renewal Status stays null and is shown as Status not supplied, without inferring a workflow state.
- Council count is the distinct count of council names in the filtered records.
- Navigation primary counts use full CST report totals. Health-board groups and primary-youth charts explicitly show crew-linked values. They can differ because unmatched history and duplicate lookup keys remain in the full report.
- JSON reportSummary contains national and CST totals, comparisonDate and aggregate coverage only. Crew JSON/CSV values are unchanged; no unmatched records are assigned to crews. A nonzero measurement assigned to a Coming Soon Unit ID stops summary reconciliation rather than silently entering main totals.
- Current production builds require Primary_Youth headers CST, Youth, Last_Yr, UnitID; Renewal headers CST, Total Adults, Unit_ID; and UnitMetric headers CST, Total Youth, UnitID. The legacy header-only template covers the crew/health contract; add these report sources and saved Dashboard summaries before building a production dashboard.

The authoritative implementation is `src/app.js`; these definitions document its current behavior.

## Privacy boundary

The extractor uses an allowlist: only the output fields listed in `scripts/refresh_data.py` are written. Contact names, email addresses, phone numbers, meeting addresses, websites, and charter-organization fields are not mapped.

The build validation also rejects generated keys matching these protected field families:

- `beascoutcontact`
- `beascoutemail`
- `beascoutphone`
- `beascoutaddress`
- `crewwebsite`
- `charterorg`

Keep the real workbook under `source/`; that directory is ignored by Git. Do not commit credentials, signed URLs, or private workbook exports.

## End-to-end reconstruction

1. Clone the repository.
2. Install `requirements.txt`.
3. Copy `templates/Venturing-workbook-template.xlsx` to `source/Venturing.xlsx`, or adapt an existing export to the documented sheet and header names.
4. Enter the snapshot date in `Dashboard!B2` and populate the `Crews` and `UnitMetric` rows.
5. Generate and validate the dashboard data:

```bash
automation/national-venturing-dashboard/build_national_venturing_dashboard.sh --source source/Venturing.xlsx
```

6. Serve the repository root over HTTP:

```bash
python3 -m http.server 8000
```

7. Open `http://localhost:8000/src/` and verify the default view, a CST filter, a council filter, a crew detail, and Reset/All behavior.

The build stops when required worksheets or headers are absent, crew IDs are duplicated, generated row counts do not reconcile, UnitMetric join counts do not reconcile, the CSV is missing, or protected field keys are exposed.

## File flow

```text
source/Venturing*.xlsx
        |
        v
scripts/refresh_data.py
        |
        +--> data/dashboard-data.json --> src/app.js --> browser dashboard
        |
        +--> data/crews.csv -----------> CSV download
```

`index.html` redirects GitHub Pages visitors to `src/`. GitHub Pages is configured to publish from the root of `main` with HTTPS enforced.

## Historyless publication

The publisher preserves the Sea Scout project's historyless approach. It reads the current remote tree, overlays only the explicitly selected files, creates a new parentless commit, and force-pushes it with a lease. It refuses to run unless the checked-out branch is `main` and `origin` exactly matches `--expected-remote` or `VENTURING_DASHBOARD_REMOTE_URL`.

For data-only refreshes, the default selected files are `data/crews.csv` and `data/dashboard-data.json`. For source or documentation changes, pass those paths explicitly. GitHub credentials are read from `GH_TOKEN`, `GITHUB_TOKEN`, or the local token file named in the publisher; credentials are never stored in the repository.

## Regression checks

Run `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`. Checks exercise unmatched historical coverage, rejection of crew-linked national substitutions, independent saved Dashboard/CST reconciliation, missing cached totals, Coming Soon nonzero measurements, and undefined zero-baseline percentages. No real source workbook is included in the tests.

Training regressions cover a saved overall Yes with a blank leader flag, a blank overall indicator with both leaders Yes, an explicit No, an unmatched crew, and a missing required Trained column. With Node available for development, run `node --test tests/training.test.cjs` for the all-crews training denominator, empty views, and source-indicator status/filter behavior. The deployed dashboard needs no Node runtime.

Indicator regressions also verify preserved officer dates and numeric continuation values (including negative, zero and greater-than-one), rejection of invalid types, source-score progress and unavailable denominators, the source Growth filter, and missing primary-change chart coverage. Run `node --test tests/*.test.cjs` for all browser calculation regressions. The build independently reconciles all source flags, officer dates, numeric continuation values, workflow blanks, score bounds and the schema allowlist.

## Hardening checks

The build stages both outputs privately, validates the complete pair, then promotes them. A validation failure leaves existing outputs untouched. A caught replacement error rolls back files already replaced; a process or system crash is not a two-file filesystem transaction. A timestamp-only rebuild preserves existing bytes. A direct extractor invocation still writes its selected output directory; use the build wrapper for validated promotion.

Consumed source cells must have usable saved formula results and cannot contain Excel errors. A typed saved empty string is accepted; an absent cache is rejected, including officer dates, numeric continuation values, source flags and summary fields. Duplicate normalized headers and Unit IDs fail. Independent checks require the exact crew population, every indicator key, exact saved scores (with the documented fallback), the contract version, snapshot date, and exact source Coming Soon IDs.

The browser rejects old/malformed indicator contracts before rendering. Score labels, averages and progress exclude invalid numeric types or scores outside 0–5. Renewal horizons use UTC calendar-day differences, avoiding daylight-saving shifts. Regression tests exercise missing caches versus saved blanks, incorrect in-range scores, omitted/duplicate records, failed output promotion and mixed contract payloads.
