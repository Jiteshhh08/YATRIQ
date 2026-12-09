# Synthetic timetable fixture

**This directory contains generated data, not railway records.**

`western-line-timetable.csv` is produced by `pipeline/synthetic.py`. It uses
real station names and their order on the Western Line between Churchgate and
Andheri, but every service, departure time, running time, and dwell time is
invented. It exists so the validation pipeline, API, and UI can be exercised
without an approved dataset.

- Every row has `data_type=synthetic_scheduled`.
- Every service id starts with `SYN-`.
- The release builder carries `isSynthetic: true` and disables prediction.

Regenerate both the CSV and `metadata.json` with:

```sh
python -m pipeline.synthetic
```

Do not use this fixture to train, evaluate, or claim delay-prediction
performance, and do not present it as a real timetable.
