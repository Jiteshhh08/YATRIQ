-- 001_core.sql
-- Source provenance, releases, network identity, and quality reports.
-- PostGIS is intentionally absent: no spatial query is implemented yet.

CREATE TABLE dataset_sources (
    source_id            text PRIMARY KEY,
    publisher            text NOT NULL,
    provenance           text NOT NULL,
    source_url           text,
    retrieved_on         date,
    licence              text NOT NULL,
    commercial_use       text,
    geographic_coverage  text NOT NULL,
    time_range           text NOT NULL,
    granularity          text NOT NULL,
    actual_or_scheduled  text NOT NULL,
    known_limitations    jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at           timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE data_releases (
    release_id            text PRIMARY KEY,
    schema_version        text NOT NULL,
    data_type             text NOT NULL CHECK (data_type IN ('scheduled', 'synthetic_scheduled')),
    is_synthetic          boolean NOT NULL,
    timetable_version     text NOT NULL,
    generated_at          timestamptz NOT NULL,
    source_id             text NOT NULL REFERENCES dataset_sources (source_id),
    prediction_available  boolean NOT NULL DEFAULT false,
    prediction_unavailable_reason text,
    observed_event_count  integer NOT NULL DEFAULT 0 CHECK (observed_event_count >= 0),
    limitations           jsonb NOT NULL DEFAULT '[]'::jsonb,
    dataset_checksum      text NOT NULL,
    quality_status        text NOT NULL CHECK (quality_status IN ('passed', 'passed_with_warnings')),
    created_at            timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE routes (
    route_id       text PRIMARY KEY,
    name           text NOT NULL,
    coverage_note  text
);

CREATE TABLE stations (
    station_id  text PRIMARY KEY,
    name        text NOT NULL,
    UNIQUE (name)
);

CREATE TABLE route_stations (
    route_id          text NOT NULL REFERENCES routes (route_id) ON DELETE CASCADE,
    direction         text NOT NULL CHECK (direction IN ('up', 'down')),
    station_id        text NOT NULL REFERENCES stations (station_id),
    station_sequence  integer NOT NULL CHECK (station_sequence > 0),
    PRIMARY KEY (route_id, direction, station_sequence),
    UNIQUE (route_id, direction, station_id)
);

CREATE TABLE data_quality_reports (
    report_id   bigserial PRIMARY KEY,
    release_id  text NOT NULL REFERENCES data_releases (release_id) ON DELETE CASCADE,
    status      text NOT NULL,
    counts      jsonb NOT NULL,
    issues      jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

