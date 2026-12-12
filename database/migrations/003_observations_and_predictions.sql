-- 003_observations_and_predictions.sql
-- Actual observations, model registry, and prediction outputs are separate
-- tables. A synthetic or scheduled row can never satisfy the observed checks.

CREATE TABLE observed_events (
    event_id             bigserial PRIMARY KEY,
    service_id           text REFERENCES train_services (service_id) ON DELETE RESTRICT,
    service_date         date NOT NULL,
    station_id           text NOT NULL REFERENCES stations (station_id),
    observed_arrival     timestamptz,
    observed_departure   timestamptz,
    source_id            text NOT NULL REFERENCES dataset_sources (source_id),
    timetable_version    text,
    match_status         text NOT NULL DEFAULT 'matched' CHECK (match_status IN ('matched', 'unmatched')),
    quality_flag         text NOT NULL DEFAULT 'unreviewed'
                         CHECK (quality_flag IN ('unreviewed', 'accepted', 'rejected')),
    data_type            text NOT NULL DEFAULT 'observed' CHECK (data_type = 'observed'),
    recorded_at          timestamptz NOT NULL DEFAULT now(),
    CHECK (observed_arrival IS NOT NULL OR observed_departure IS NOT NULL),
    CHECK ((match_status = 'unmatched' AND service_id IS NULL)
        OR (match_status = 'matched' AND service_id IS NOT NULL))
);

CREATE INDEX observed_events_date_station_idx
    ON observed_events (service_date, station_id);
CREATE INDEX observed_events_service_idx
    ON observed_events (service_id);

CREATE TABLE model_versions (
    model_version        text PRIMARY KEY,
    name                 text NOT NULL,
    trained_at           timestamptz NOT NULL,
    training_release_id  text REFERENCES data_releases (release_id),
    data_type            text NOT NULL DEFAULT 'observed' CHECK (data_type = 'observed'),
    feature_schema       jsonb NOT NULL,
    metrics              jsonb NOT NULL,
    artefact_path        text NOT NULL,
    limitations          jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at           timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE predictions (
    prediction_id           bigserial PRIMARY KEY,
    model_version           text NOT NULL REFERENCES model_versions (model_version),
    service_id              text NOT NULL REFERENCES train_services (service_id),
    service_date            date NOT NULL,
    station_id              text NOT NULL REFERENCES stations (station_id),
    predicted_delay_minutes numeric(6, 2) NOT NULL,
    predicted_arrival       timestamptz,
    request_context         jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at              timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX predictions_service_idx
    ON predictions (service_id, service_date, station_id);

