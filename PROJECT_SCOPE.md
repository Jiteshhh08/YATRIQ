# YATRIQ --- Project Scope and Requirements

## 1. Product definition

YATRIQ is an AI-assisted railway delay intelligence and decision-support
prototype for Mumbai suburban railways. It analyses railway data to
understand and predict delay patterns. It is not a replacement for
existing timetable or train-status applications.

## 2. Problem statement

Passengers can already access timetable and train-status information
through existing services. The gap YATRIQ intends to investigate is
whether historical and operational data can provide useful
forward-looking intelligence: - How much delay might a service
experience at a later station? - Where do delays recur? - How does a
delay at one point relate to downstream delays? - What can a simulation
reveal about hypothetical service adjustments?

This is a project hypothesis, not a proven market gap. The team must
validate prediction quality and user value.

## 3. Users

### Passenger

Needs understandable estimates and disruption context. The UI must
distinguish a scheduled time from an observed time and a model
prediction.

### Railway/transport analyst

Needs historical analysis, corridor-level patterns, model evaluation,
and what-if simulation outputs. The prototype does not make operational
decisions.

## 4. Functional requirements

### MVP --- must have

-   Import and catalogue a selected dataset.
-   Produce a data-quality report.
-   Represent stations and an ordered corridor.
-   Analyse scheduled and observed event data where available.
-   Calculate historical delay distributions.
-   Train and evaluate at least one baseline and one ML model if valid
    labels exist.
-   Show prediction performance transparently.
-   Expose validated predictions through an API.
-   Visualise delay patterns in a basic dashboard.

### Later --- conditional on data

-   Arrival-time estimates for more stations.
-   Delay propagation analysis.
-   Recurring congestion pattern analysis.
-   Multi-corridor comparison.
-   Passenger notifications.
-   What-if timetable simulation.
-   More advanced optimisation under explicitly modelled constraints.

## 5. Non-functional requirements

-   Reproducible data pipeline.
-   Documented dataset provenance and licence.
-   Model version traceability.
-   Clear handling of missing or stale data.
-   Secure handling of credentials.
-   Responsive web interface.
-   No unsupported claims about prediction accuracy or live data.

## 6. Acceptance criteria for the first ML milestone

The first ML milestone is accepted only when: 1. The dataset has a
documented source, licence, geographic coverage, and time coverage. 2.
Actual running observations are distinguishable from scheduled times. 3.
Delay labels can be calculated consistently. 4. A chronological or
train-run-grouped holdout set is used. 5. A simple baseline is
evaluated. 6. At least one ML model is evaluated on the same holdout. 7.
Metrics and error distributions are reported. 8. The model's limitations
and unsupported use cases are documented.

If no suitable actual-running observations are found, the team must
switch to a clearly labelled descriptive-analysis prototype or obtain a
suitable dataset. It must not pretend timetable-only data can train a
real delay predictor.

## 7. Constraints and exclusions

-   No paid datasets are assumed.
-   No railway organisation data access is assumed.
-   No guaranteed live GPS or operational feed is assumed.
-   No integration with signalling, interlocking, or train control.
-   No automatic timetable publication or service rescheduling.
-   Full Mumbai network coverage is not a first-release requirement.

## 8. Success measures

Technical: - Data completeness and validation pass rate. - Baseline
versus model MAE/RMSE. - Error by station, direction, and time window. -
Prediction coverage. - Reproducibility of training/evaluation.

Product: - Whether users understand the difference between schedule and
prediction. - Whether analyst users find the delay patterns
actionable. - Whether predictions provide value beyond a static
timetable or historical average.

A successful academic prototype demonstrates measured value on a defined
dataset and corridor, not simply a large feature list.
