# Observation Protocol — Collecting Mumbai Suburban Running Times

This is the field procedure for **Route A**: collecting first-hand
actual-running observations so Phase 4 (delay modelling) can be unblocked. It
is administrative fieldwork using public information, not infrastructure
access. No signalling, interlocking, train-control, or railway IT system is
involved.

**Status:** no observations have been collected yet. Until they exist and are
matched to a verified timetable, the repository correctly reports
`observedEventCount: 0` and Phase 4 stays blocked.

## 1. What you are collecting, and why

The model needs one thing the repository does not have: **what actually
happened**, matched to **what was scheduled** for the same train at the same
station.

A row in `data/observations/observation_template.csv` is one station event:

```text
data_type,service_id,service_date,direction,station_id,station_name,station_sequence,
scheduled_arrival,scheduled_departure,actual_arrival,actual_departure,
arrival_reported,departure_reported,run_status,source_id,observed_by,notes
```

Every timestamp must carry `+05:30`. The validator rejects anything else so
that a server in another timezone cannot silently shift your times.

Illustrative shape only — this is **not** a record and must not be pasted into
a data file:

```text
observed,,2026-12-14,down,st-dadar,Dadar,,2026-12-14T08:12:00+05:30,2026-12-14T08:13:00+05:30,2026-12-14T08:14:30+05:30,2026-12-14T08:15:10+05:30,true,true,completed,manual-observer-1,jj,platform 4
```

Leave `service_id` and `station_sequence` empty during collection. The matcher
fills them from a verified timetable, because Mumbai locals have no public run
number you can read off a platform.

## 2. Where to stand

Recommended corridor, matching the 16 stations already modelled:

| Direction (`direction`) | Route | Stations to consider |
| --- | --- | --- |
| `down` | Churchgate → Andheri | Dadar (platform 4 side), Bandra, Andheri |
| `up` | Andheri → Churchgate | Dadar (platform 3 side), Bandra, Andheri |

Start with **Dadar** and **Andheri**. They are busy, easy to reach, and every
service passes through them. Use only public passenger areas. Never enter
tracks, signal cabins, relay rooms, or staff-only areas.

Station IDs must match the release exactly:

```text
st-churchgate, st-marine-lines, st-charni-road, st-grant-road,
st-mumbai-central, st-mahalaxmi, st-lower-parel, st-prabhadevi,
st-dadar, st-matunga-road, st-mahim-junction, st-bandra,
st-khar-road, st-santacruz, st-vile-parle, st-andheri
```

## 3. What to write down

For each train that stops or passes the platform you are watching:

| Field | How to fill it |
| --- | --- |
| `data_type` | Always `observed`. |
| `service_date` | The operating day (`YYYY-MM-DD`), not the clock date after midnight. |
| `direction` | `down` = towards Andheri, `up` = towards Churchgate. |
| `station_id` / `station_name` | From the table above. |
| `scheduled_arrival` | Scheduled arrival at this station, from the published timetable. |
| `scheduled_departure` | Scheduled departure at this station, from the published timetable or the scheduled column of the display. |
| `actual_arrival` | Clock time the train came to a stand at the platform. |
| `actual_departure` | Clock time the train began moving. |
| `arrival_reported` | `true` if you saw it directly; `false` if you inferred it. |
| `departure_reported` | Same for departure. |
| `run_status` | `completed`, `cancelled`, `partially_cancelled`, `diverted`, `skipped`, or `unknown`. |
| `source_id` | Stable label for the collection effort, e.g. `field-dadar-2026-12`. |
| `observed_by` | Your initials or a pseudonym. Do not use someone else's name without consent. |
| `notes` | Platform number, crowding, whether the time came from a display, anything odd. |

At a terminus only one of arrival/departure applies; leave the other blank.
That is allowed and is not a missing value to be filled in later.

### Scheduled vs displayed vs actual

- **Scheduled** is the published timetable time. Never write a display's
  "expected" or "running late" value into `scheduled_*`. If the platform board
  only shows an estimate, take the scheduled time from the timetable PDF.
- **Actual** is what you personally observe. If you only heard an announcement
  and did not see the train, set `arrival_reported=false` and say why in
  `notes`, or skip the row.
- **Never** copy an app's ETA into `actual_*`. That is a prediction, not an
  observation, and it would contaminate the labels.

### Clock discipline

Sync your phone to network time at the start of each session. Write times to
the minute; the matcher tolerates ±3 minutes by default. If your phone drifts,
record the offset in `notes` (for example `clock +40s`). A consistent offset is
recoverable; an unknown one is not.

### When something is cancelled, skipped, or diverted

Record the row with `run_status=cancelled` or `partially_cancelled` and leave
the actual time empty. Do not invent a time and do not delete the row — the
absence is itself information for reliability analysis.

## 4. Session plan that reaches the target

Project targets are **≥ 1,000 labelled events**, **≥ 10 service dates**, and
**≥ 2 stations**, recorded in `TRAINING_TARGETS`.

Throughput estimate: a 2-hour peak session watching one platform group in both
directions yields roughly **50–60 rows** (a local every 2–4 minutes at Dadar).
That means about **20 sessions** to reach 1,000 rows.

Suggested four-week plan:

| Week | Sessions | Focus |
| --- | --- | --- |
| 1 | 3 × 2h | Dadar, morning peak; learn the routine |
| 2 | 4 × 2h | Dadar + Andheri, morning + evening peak |
| 3 | 5 × 2h | Both stations, both peaks, one Saturday |
| 4 | 5 × 2h | Cover a disrupted day (rain, signal failure) |
| 5 | 3 × 2h | Fill gaps and repeat weak time bands |

Practical rules:

- Cover both directions and both peak/off-peak. A model trained only on
  on-time mornings will not generalise.
- Record **bad days** too. If you only collect when trains run well, the
  labels are biased.
- Enter the rows the same day. Same-day entry catches transcription errors
  while you still remember the session.
- Keep your paper/phone notes until the CSV has passed validation.

## 5. Validate before you trust the file

From the repository root, using the project virtual environment:

```powershell
ml-service\.venv\Scripts\python.exe -m pipeline.ingest_observations `
  --input data/observations/western-line-2026-12-14-dadar.csv
```

This checks the schema, timestamps, delay plausibility, duplicates, and
station-name consistency, then writes
`data/observations/observations_quality_report.json` with counts, delay
summary, and collection progress.

Common errors and what they mean:

| Code | Meaning | Fix |
| --- | --- | --- |
| `MISSING_REQUIRED_FIELD` | A mandatory column is empty | Fill it; do not guess |
| `INVALID_TIMESTAMP` | No `+05:30` offset, or not ISO 8601 | Rewrite as `YYYY-MM-DDTHH:MM:SS+05:30` |
| `MISSING_ACTUAL_TIME` | Scheduled time but no actual | Add the actual, or set `run_status=cancelled` |
| `IMPLAUSIBLE_DELAY` | More than 180 minutes late | Check you matched the right train |
| `DUPLICATE_OBSERVATION` | Same service/station/time twice | Delete the duplicate |
| `DATA_TYPE_NOT_OBSERVED` | Pasted a scheduled/synthetic row | Observations only |
| `SERVICE_ID_UNRESOLVED` | Warning: service not yet matched | Expected before matching |

## 6. Matching to a real timetable

Matching is separate and only works with a **verified, non-synthetic** release:

```powershell
ml-service\.venv\Scripts\python.exe -m pipeline.ingest_observations `
  --input data/observations/western-line-2026-12-14-dadar.csv `
  --timetable data/processed/timetable_release.json
```

The committed release is synthetic, so this command currently refuses to run.
That refusal is the correct behaviour: a synthetic schedule cannot label real
observations. Once a real WR timetable for the observation dates is available,
it replaces the synthetic release and matching fills `service_id` and
`station_sequence`.

## 7. Safety, privacy, and permission

- Stay in public areas; never cross tracks or enter operational areas.
- Follow station staff instructions immediately. If asked to stop, stop.
- Do not photograph or record identifiable people without consent.
- Do not claim to represent Western Railway, CRIS, or any operator.
- Do not access or scrape internal railway systems.
- Keep the collected file free of personal data beyond your own observer label.
- A published timetable may be used for reference; **do not commit a copied
  timetable PDF** to Git unless its redistribution terms are documented in
  `data/README.md`.

## 8. What happens after you hand over the file

1. Rows are validated and matched against the real timetable.
2. Match rate, missingness, duplicates, and delay distribution are reported.
3. The readiness gate in `ml-service/app/training.py` is run.
4. If it passes: leakage-safe features, a baseline, and a model are compared on
   a chronological, train-run-aware holdout; MAE/RMSE and coverage are reported.
5. `/predict` and the dashboard prediction tab are enabled only if that
   evaluation exists. If the model cannot beat the baseline, Phase 4 closes
   with a negative report — no fabricated performance.

## 9. What not to do

- Do not fill missing actual times with scheduled times.
- Do not label a row `observed` when it came from an app forecast.
- Do not merge observations into the timetable release; they stay separate.
- Do not train on a handful of rows and call Phase 4 complete.
- Do not add synthetic observations to reach the targets.
