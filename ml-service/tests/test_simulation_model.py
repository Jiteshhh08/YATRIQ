import math

from app.features import FEATURE_NAMES, FeatureError, feature_row_from_observation, feature_vector
from app.simulation_model import simulation_status
from app.train_simulation import fit_ridge, predict


def _observation(**overrides):
    row = {
        "direction": "down",
        "stationSequence": 5,
        "stationCount": 16,
        "scheduledArrival": "2026-12-14T08:15:00+05:30",
        "scheduledDeparture": "2026-12-14T08:16:00+05:30",
        "scheduledDwellMinutes": 1.0,
        "segmentRunMinutes": 2.5,
        "serviceDurationMinutes": 50.0,
        "arrivalDelayMinutes": 4.0,
        "isPeak": True,
        "dataType": "synthetic_simulated",
        "isSimulation": True,
        "simulationId": "test-simulation",
    }
    row.update(overrides)
    return row


def test_feature_vector_matches_declared_names():
    features = feature_row_from_observation(_observation())
    assert len(features) == len(FEATURE_NAMES)
    assert all(math.isfinite(value) for value in features)


def test_feature_vector_encodes_schedule_context():
    row = _observation()
    features = dict(zip(FEATURE_NAMES, feature_row_from_observation(row)))
    assert features["station_sequence"] == 5
    assert features["is_peak"] == 1.0
    assert features["is_morning_peak"] == 1.0
    assert features["is_evening_peak"] == 0.0
    assert features["is_down_direction"] == 1.0
    assert features["station_5"] == 1.0
    assert features["station_6"] == 0.0


def test_feature_vector_requires_scheduled_arrival():
    context = {
        "direction": "down",
        "stationSequence": 1,
        "stationCount": 2,
        "scheduledArrival": None,
        "scheduledDeparture": None,
        "scheduledDwellMinutes": 0.0,
        "segmentRunMinutes": 0.0,
        "serviceDurationMinutes": 10.0,
    }
    try:
        feature_vector(context)
    except FeatureError:
        pass
    else:
        raise AssertionError("expected a missing scheduled arrival to be rejected")


def test_ridge_beats_zero_delay_on_a_learnable_relationship():
    rows = []
    for index in range(40):
        station = 2 + (index % 10)
        peak = index % 2 == 0
        delay = 1.0 + station * 0.5 + (2.0 if peak else 0.0)
        rows.append(
            _observation(
                stationSequence=station,
                arrivalDelayMinutes=delay,
                scheduledArrival=f"2026-12-14T{8 if peak else 12:02d}:00:00+05:30",
                isPeak=peak,
            )
        )

    model = fit_ridge(rows)
    predictions = [predict(model, feature_row_from_observation(row)) for row in rows]
    errors = [abs(estimate - row["arrivalDelayMinutes"]) for estimate, row in zip(predictions, rows)]
    zero_errors = [abs(row["arrivalDelayMinutes"]) for row in rows]
    assert sum(errors) / len(errors) < sum(zero_errors) / len(zero_errors)


def test_simulation_status_is_available_and_labelled():
    status = simulation_status()
    assert status["available"] is True
    assert status["mode"] == "simulation"
    assert status["isSimulation"] is True
    assert status["model"]["name"] == "simulation-ridge-delay"
    assert status["metrics"]["sampleCount"] > 0
    assert status["baselines"]["zeroDelayMaeMinutes"] > status["metrics"]["maeMinutes"]
