-- 002_timetable.sql
-- Scheduled services and station events. Scheduled data is never stored in
-- the observed_events table and vice versa.

CREATE TABLE train_services (
    service_id             text PRIMARY KEY,
    release_id             text NOT NULL REFERENCES data_releases (release_id) ON DELETE CASCADE,
    route_id               text NOT NULL REFERENCES routes (route_id),
    direction              text NOT NULL CHECK (direction IN ('up', 'down')),
    towards                text NOT NULL,
    service_date           date NOT NULL,
    data_type              text NOT NULL CHECK (data_type IN ('scheduled', 'synthetic_scheduled')),
    origin_station_id      text NOT NULL REFERENCES stations (station_id),
    destination_station_id text NOT NULL REFERENCES stations (station_id),
    first_departure        timestamptz,
    last_arrival           timestamptz,
    duration_minutes       integer CHECK (duration_minutes IS NULL OR duration_minutes >= 0),
    station_count          integer NOT NULL CHECK (station_count > 0),
    created_at             timestamptz NOT NULL DEFAULT now(),
    CHECK (origin_station_id <> destination_station_id)
);

CREATE TABLE scheduled_events (
    service_id            text NOT NULL REFERENCES train_services (service_id) ON DELETE CASCADE,
    station_id            text NOT NULL REFERENCES stations (station_id),
    station_sequence      integer NOT NULL CHECK (station_sequence > 0),
    scheduled_arrival     timestamptz,
    scheduled_departure   timestamptz,
    data_type             text NOT NULL CHECK (data_type IN ('scheduled', 'synthetic_scheduled')),
    PRIMARY KEY (service_id, station_sequence),
    UNIQUE (service_id, station_id),
    CHECK (scheduled_arrival IS NOT NULL OR scheduled_departure IS NOT NULL)
);

CREATE INDEX train_services_route_date_idx
    ON train_services (route_id, service_date, direction, first_departure);
CREATE INDEX scheduled_events_station_idx
    ON scheduled_events (station_id, service_id);

