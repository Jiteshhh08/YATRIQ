# YATRIQ --- Dataset Strategy and Data Governance

## 1. Non-negotiable rule

**A timetable is not an actual-running dataset.**

A timetable provides planned arrival/departure times. To train and test
a delay-prediction model, YATRIQ needs actual observed arrival/departure
times (or another defensible observed-delay source) matched to the
relevant train service, station, date, and timetable version.

Do not label scheduled values as actual values. Do not generate
synthetic labels and present them as real operational performance.

## 2. Candidate sources to investigate

These are leads for inspection, not a guarantee that the source contains
complete Mumbai suburban actual-running data.

  ---------------------------------------------------------------------------------------------------------------------------------------------
  Candidate                                                                                     Potential use           Main limitation /
                                                                                                                        validation needed
  --------------------------------------------------------------------------------------------- ----------------------- -----------------------
  [Western Railway Mumbai Suburban                                                              Scheduled services and  Planned times only
  timetable](https://wr.indianrailways.gov.in/offerings/custom/Mumbai%20Suburban/preview/523)   station sequence        unless additional
                                                                                                                        observed data is
                                                                                                                        supplied

  [Central Railway                                                                              Scheduled services and  Planned times only
  timetable](https://cr.indianrailways.gov.in/offerings/schemes-and-services/preview/1122)      station sequence        unless additional
                                                                                                                        observed data is
                                                                                                                        supplied

  [RSTGCN research repository](https://github.com/KoyenaChowdhury/RSTGCN)                       Research reference and  Check exact geography,
                                                                                                possible Indian railway date range, data
                                                                                                delay data              fields, licence, and
                                                                                                                        whether Mumbai locals
                                                                                                                        are represented

  [Indian Railway Delays dataset on Hugging                                                     Candidate               Third-party derived
  Face](https://huggingface.co/datasets/pjay-in/indian-railways-delays)                         scheduled/actual timing source; verify
                                                                                                records                 provenance, coverage,
                                                                                                                        field meaning, licence,
                                                                                                                        and Mumbai suburban
                                                                                                                        inclusion

  [Hugging Face Indian Railways runs](https://huggingface.co/datasets/yadavsaurabh/indian-railways-runs)   Stop-level actual      GPL-3.0; third-party
                                                                                                arrivals for selected   harvest; partial and
                                                                                                Mumbai EMU runs         uneven coverage; no
                                                                                                                        official validation;
                                                                                                                        local-only pending a
                                                                                                                        redistribution decision

  [OpenStreetMap / Geofabrik India extract](https://download.geofabrik.de/asia/india.html)      Station and geographic  Community map data; not
                                                                                                context                 train operations or
                                                                                                                        delay observations

  [IMD API reference](https://api.imd.gov.in/public/api_reference.html)                         Weather context if      Check API access,
                                                                                                usable historical       terms, historical
                                                                                                weather observations    availability,
                                                                                                can be obtained         location/time matching
  ---------------------------------------------------------------------------------------------------------------------------------------------

### 2.1 Selected third-party observed source (local-only)

`yadavsaurabh/indian-railways-runs` is the only inspected source that contains
usable stop-level actual arrivals for the Churchgate–Andheri corridor. It is
**not** official and **not** live.

| Field | Assessment |
| --- | --- |
| Publisher | Independent third-party dataset author; rows harvested from the public `live_status` cache behind whereismytrain.in. |
| Provenance | One request per train per day, flattened to one row per scheduled stop. Not affiliated with or endorsed by whereismytrain.in or Indian Railways. |
| Licence | Dataset card declares GPL-3.0. Raw files, derived releases, and model artefacts stay out of Git because redistribution is not being relied on. |
| Geography | Churchgate–Andheri, Western Line, Mumbai; 16 stations; full-corridor slow EMU runs only. |
| Time range used | Service dates `2026-01-01`–`2026-08-31`; train on `2026-01-01`–`2026-08-22`, holdout `2026-08-23`–`2026-08-31`. |
| Granularity | Stop-level actual arrival to the minute, with a `reported` flag. |
| Actual vs scheduled | Actual arrival is present only for `reported == 1` stops. Blanks are absence of evidence, not on-time running. |
| Missingness | Strongly station-skewed. Marine Lines, Charni Road, and Grant Road have very few labels; Bandra and Mahim Junction dominate. |
| Reliability | Plausibility guards only; not independently validated against railway records. |

The dataset card also states that delay is reported as `0` for both on-time and
early running, so the model target is `max(0, actual arrival - scheduled
arrival)`, not the source delay column. The local release reports coverage,
exclusions, and per-station sample counts. See
[`OBSERVED_MODEL.md`](OBSERVED_MODEL.md).

## 3. Dataset approval checklist

Before using any dataset, record:

  -----------------------------------------------------------------------
  Field                               Required check
  ----------------------------------- -----------------------------------
  Publisher                           Who created or maintains it?

  Provenance                          Original, official, scraped, or
                                      derived?

  Licence                             Is research use allowed? Is
                                      redistribution allowed?

  Commercial use                      Is commercial use explicitly
                                      allowed, prohibited, or unclear?

  Geography                           Does it actually include the
                                      selected Mumbai corridor?

  Time range                          Which dates and timetable periods
                                      are covered?

  Granularity                         Train-run, station-event, section,
                                      or daily aggregate?

  Actual vs scheduled                 Are observations genuinely actual
                                      running times?

  Identifiers                         Can train, station, direction, and
                                      date be matched?

  Missingness                         What proportion of required fields
                                      is absent?

  Reliability                         Are values independently verifiable
                                      or plausibility-checkable?

  Terms                               Are API limits, attribution, and
                                      retention conditions documented?
  -----------------------------------------------------------------------

If licence terms are unclear, do not redistribute the data or use it in
a commercial product until clarified.

## 4. Minimum schema for delay modelling

A usable event-level record should ideally contain:

-   `service_id` or another stable service identifier
-   `service_date`
-   `station_id`
-   `direction`
-   `scheduled_arrival`
-   `actual_arrival`
-   `scheduled_departure` (if available)
-   `actual_departure` (if available)
-   `source_id`
-   `timetable_version`

Delay can then be defined consistently, for example:

`arrival_delay_minutes = actual_arrival - scheduled_arrival`

Handle midnight crossings and timezone consistently. Store timestamps in
a standard format (UTC internally where appropriate) and render local
time as Asia/Kolkata.

## 5. Data quality checks

At minimum: - Duplicate event detection. - Missing train, station, date,
or timestamp checks. - Valid station sequence checks. - Timestamp
parsing and timezone checks. - Midnight rollover handling. - Negative or
implausible running-time checks. - Scheduled-versus-actual field
verification. - Timetable-version matching. - Outlier review rather than
automatic deletion. - Coverage report by date, service, station, and
direction.

Keep raw source data immutable where licence permits. Save cleaned data
as a reproducible transformation, not as a replacement for the raw
source.

## 6. Feature availability and leakage

Only use features that would have been known at the moment the
prediction is made. Examples may include: - Scheduled time and station
sequence. - Service direction and time-of-day. - Day of week and
public-holiday flag, if correctly sourced. - Previously observed delay
at an earlier station, if available before prediction. - Historical
delay statistics calculated only from earlier data. - Weather
observations or forecasts only if their timestamps match what would have
been available.

Do not use the actual arrival time at the target station as an input
feature. That would leak the answer into the model.

## 7. Fallback if no actual-running data is available

If the team cannot obtain valid actual arrival/departure
observations: 1. Build timetable and network data ingestion. 2. Perform
descriptive schedule analysis (frequency, headway, service span, station
spacing). 3. Build a clearly labelled synthetic simulation for algorithm
testing, if useful. 4. Label all simulated events and outputs as
synthetic. 5. Do not report synthetic-data accuracy as real-world
delay-prediction performance. 6. Keep the delay prediction objective
blocked until valid observed labels are obtained.

## 8. Suggested data inventory

Maintain `data/README.md` with one entry per dataset:

``` text
Dataset name:
Publisher / owner:
Source URL:
Retrieved on:
Licence / terms:
Commercial-use status:
Geographic coverage:
Date coverage:
Rows / files:
Important columns:
Actual or scheduled:
Known limitations:
Transformation script:
Checksum / version:
```
