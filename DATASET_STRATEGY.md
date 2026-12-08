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

  [OpenStreetMap / Geofabrik India extract](https://download.geofabrik.de/asia/india.html)      Station and geographic  Community map data; not
                                                                                                context                 train operations or
                                                                                                                        delay observations

  [IMD API reference](https://api.imd.gov.in/public/api_reference.html)                         Weather context if      Check API access,
                                                                                                usable historical       terms, historical
                                                                                                weather observations    availability,
                                                                                                can be obtained         location/time matching
  ---------------------------------------------------------------------------------------------------------------------------------------------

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
