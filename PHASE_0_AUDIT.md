# Phase 0 — Dataset Feasibility Audit

**Audit date:** 2026-12-09  
**Decision:** **NO-GO** for supervised delay prediction on Mumbai suburban services. Proceed with timetable-only descriptive analysis unless a source with verified, permitted actual-running observations is established.

This is a source and published-metadata audit. No candidate operational dataset was downloaded into the repository or independently parsed during this audit. Thus no Mumbai corridor has passed record-level coverage or data-quality validation. The outcome is an explicit fallback decision under the roadmap's Phase 0 exit condition, not a claim that no such data exists.

## Sources reviewed

### Western Railway suburban timetable

- **Publisher/source:** Western Railway, Government of India, [Mumbai Suburban timetable page](https://wr.indianrailways.gov.in/offerings/custom/Mumbai%20Suburban/preview/523); linked PTT 78 PDFs include station-wise train timings and identify timetable effective dates. A retrieved PTT 78 timetable is effective 2026-05-01.
- **Accessed:** 2026-12-09.
- **Licence/terms:** No dataset reuse licence was identified on the reviewed page. Confirm terms before redistribution or commercial use.
- **Geography/coverage:** Mumbai suburban schedules across WR/CR links listed on the page; the reviewed WR extract includes the Churchgate–Virar corridor. Directional and service-specific coverage varies by timetable section.
- **Dates/records:** Scheduled timetable validity only; no observation dates or actual-running event rows. A complete machine-readable record count was not established.
- **Fields/matching:** Train identifiers, station sequence and scheduled times appear in timetable tables. There are no actual values to match, and a timetable version must be recorded when extracting schedules.
- **Quality findings:** Not row-audited; PDF/table extraction, service restrictions, blank cells and midnight crossings require validation. No missingness or duplicate rate is claimed.
- **Use:** Descriptive schedule analysis only; not a source of delay labels.

### Central Railway Mumbai Suburban timetable

- **Publisher/source:** Central Railway, Government of India, [Mumbai Suburban timetable page](https://cr.indianrailways.gov.in/offerings/schemes-and-services/preview/1122), which lists Main Line and Harbour Line timetable material.
- **Accessed:** 2026-12-09.
- **Licence/terms:** No dataset reuse licence was identified on the reviewed page. Confirm terms before redistribution or commercial use.
- **Geography/coverage:** CR Mumbai suburban system, including timetable material for Main Line and Harbour Line; the page is not evidence of complete or current coverage for every branch.
- **Dates/records:** Published schedules have individual effective dates; the current page includes material with different dates. No actual-running observations or complete record count.
- **Fields/matching:** Scheduled train/station/time information only. No actual times, run-date observations, or corresponding observed timetable-version matches.
- **Quality findings:** No row-level audit; missingness and duplicates not measured. The page notes en-route suburban trains may depart up to three minutes before scheduled departure, which further distinguishes scheduled time from actual observation.
- **Use:** Descriptive schedule analysis only; not a source of delay labels.

### RSTGCN Indian Railway Network and Delays

- **Publisher/source:** Research authors, [KoyenaChowdhury/RSTGCN repository](https://github.com/KoyenaChowdhury/RSTGCN), with a linked [DataHub KGP record](https://datahubkgp.org/datasets/79deb8a0a7d361bb4f27). Repository describes station/network data and September 2024 train-level schedule and delay tables.
- **Accessed:** 2026-12-09.
- **Licence/terms:** No dataset licence was visible in the reviewed repository README/file listing. Do not redistribute or use commercially until terms are confirmed with the publisher.
- **Geography/coverage:** Described as a broad Indian Railway Network dataset (4,735 stations across 17 zones). The inspected documentation does not identify Mumbai suburban locals or any Mumbai corridor.
- **Dates/records:** Train-level data is described for September 2024. Exact counts and file sizes are not documented in the inspected README; archive contents were not downloaded/parsed.
- **Fields/matching:** Documented schemas include train number, date, station code, scheduled and actual arrivals/departures, delay, and a separate scheduled-route file with station sequence. A matching timetable version is not clearly recorded in the reviewed schema.
- **Quality findings:** Documentation notes some train-date objects have no station records. Row-level missingness, duplicates, impossible values, Mumbai service inclusion and date-level corridor coverage remain unverified.
- **Use:** Potential research lead only. Not approved for Mumbai supervised prediction until source terms and actual Mumbai suburban records are verified.

### Hugging Face — Indian Railways train delays

- **Publisher/source:** Dataset uploader `pjay-in`, [dataset card and viewer](https://huggingface.co/datasets/pjay-in/indian-railways-delays). The card describes a newer partition collected by the uploader from NTES after runs finish, plus an older partition converted from a third-party Kaggle dataset whose upstream source is unstated.
- **Accessed:** 2026-12-09.
- **Licence/terms:** Hugging Face metadata lists CC BY 4.0. The newer partition's card attributes collection to NTES (National Train Enquiry System, run by CRIS), but the reviewed materials do not establish the underlying NTES collection/redistribution permission. Resolve this before use beyond local feasibility inspection or any redistribution/commercial use. The older partition cites an MIT licence from its Kaggle uploader, while stating the underlying source is unknown.
- **Geography/coverage:** Indian Railways passenger runs generally. The card and browsable preview did not establish Mumbai suburban local train inclusion or any Mumbai corridor.
- **Dates/records:** Newer config viewer showed 9,441,571 rows and a 262 MB dataset total at audit time; preview rows were from October 2026. A precise full date span for the newer config was not verified. Older config is identified as 2025-02-08 through 2026-02-07 and has 17,522,150 retained rows after cleaning.
- **Fields/matching:** Newer schema lists train number/name, category, start date, status, station sequence, station code, scheduled/actual timestamps, reported flags, delay minutes, and run quality. These are candidate join keys for a run/station analysis; there is no demonstrated match to a Mumbai local timetable version. The preview showed the viewer's search/filter request was unavailable, and no records were downloaded or parsed for this audit.
- **Quality findings:** Uploader says new-partition times can be station-reported or estimated and provides `arrival_reported`, `departure_reported`, and `run_quality`; estimated values must not be treated as observed times. The older partition's card says it keeps 1,093,348 of 1,895,758 runs (17,522,150 of 38,428,703 rows), dropping entire runs for station/timetable mismatches (486,704), backwards actual times (279,893), no delay at any stop (27,139), delay over 12 hours (6,127), and backwards schedules (2,547). Newer-partition missingness, duplicates, suspicious records and Mumbai service coverage are not independently measured here.
- **Use:** Strongest candidate for a follow-up record-level audit, but not approved for Mumbai training. Do not conflate this national dataset's overall row count with Mumbai suburban coverage.

### OpenStreetMap / Geofabrik India extract

- **Publisher/source:** Geofabrik [India OpenStreetMap extract](https://download.geofabrik.de/asia/india.html), an extract of community-maintained OpenStreetMap data.
- **Accessed:** 2026-12-09.
- **Licence/terms:** OpenStreetMap data is under ODbL 1.0; comply with attribution and share-alike obligations as applicable.
- **Geography/coverage:** India-wide map data. It may contain station/geographic features but does not represent railway operations.
- **Dates/records:** Rolling extracts and dated snapshots are listed; no extract downloaded, so row/feature count and data version not recorded.
- **Fields/matching:** May provide geographic context, not service/date/run actual/scheduled event matches.
- **Quality findings:** No feature-level completeness or Mumbai station coverage audit performed.
- **Use:** Geographic context only; not a delay dataset.

### India Meteorological Department API reference

- **Publisher/source:** India Meteorological Department [API reference](https://api.imd.gov.in/public/api_reference.html), listed as a potential weather source.
- **Accessed:** 2026-12-09.
- **Licence/terms:** API access requirements, terms and historical-data availability were not confirmed.
- **Geography/coverage and dates:** Historical observations aligned to the selected corridor and prediction timestamps were not verified.
- **Fields/matching and quality:** No railway records; no alignment, missingness or quality assessment was performed.
- **Use:** Potential future covariate only if terms and time/location coverage are verified; not a source of railway delay labels.

## Data quality and matching decision

No candidate's actual records were independently inspected in this repository. Therefore we cannot report Mumbai-local counts, date coverage, missingness, duplicate rates, suspicious values, service/date/station/direction matching rates, or timetable-version match rates. Published schemas on the RSTGCN and Hugging Face sources indicate possible actual/scheduled fields, but schema declarations are not evidence of valid Mumbai suburban observations.

## Go/no-go and corridor

- **Supervised Mumbai suburban delay prediction: NO-GO.** No dataset has verified, permitted actual-running observations matched to scheduled Mumbai-local events and a timetable version.
- **Best-supported prediction corridor: none established.** WR/CR schedules identify corridors but are scheduled-only; the broader delay datasets have not been proven to include Mumbai local services.
- **Permitted next scope:** ingest an approved, versioned timetable for descriptive schedule analysis (service span, headways, station sequence and spacing), clearly labelled scheduled. Keep prediction disabled. Reopen the prediction decision only after an authorized source is acquired and a corridor-level data-quality report passes the matching and coverage checks.

## Sources

- [Western Railway suburban timetable page](https://wr.indianrailways.gov.in/offerings/custom/Mumbai%20Suburban/preview/523)
- [Central Railway Mumbai Suburban page](https://cr.indianrailways.gov.in/offerings/schemes-and-services/preview/1122)
- [RSTGCN data repository](https://github.com/KoyenaChowdhury/RSTGCN)
- [Hugging Face dataset card/viewer](https://huggingface.co/datasets/pjay-in/indian-railways-delays)
- [Geofabrik OpenStreetMap India extract](https://download.geofabrik.de/asia/india.html)
- [IMD API reference](https://api.imd.gov.in/public/api_reference.html)
