import pg from 'pg';

import { ApiError } from '../errors.js';

const { Pool } = pg;

const IST_TIMESTAMP = (column) =>
  `to_char(${column} AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM-DD"T"HH24:MI:SS"+05:30"')`;

const SERVICE_COLUMNS = `
  s.service_id,
  s.release_id,
  s.route_id,
  s.direction,
  s.towards,
  to_char(s.service_date, 'YYYY-MM-DD') AS service_date,
  r.timetable_version,
  s.data_type,
  s.origin_station_id,
  s.destination_station_id,
  ${IST_TIMESTAMP('s.first_departure')} AS first_departure,
  ${IST_TIMESTAMP('s.last_arrival')} AS last_arrival,
  s.duration_minutes,
  s.station_count
`;

function mapService(row) {
  return {
    serviceId: row.service_id,
    routeId: row.route_id,
    direction: row.direction,
    towards: row.towards,
    serviceDate: row.service_date,
    timetableVersion: row.timetable_version,
    dataType: row.data_type,
    originStationId: row.origin_station_id,
    destinationStationId: row.destination_station_id,
    firstDeparture: row.first_departure,
    lastArrival: row.last_arrival,
    durationMinutes: row.duration_minutes,
    stationCount: row.station_count,
    eventCount: row.station_count,
  };
}

export class PostgresStore {
  constructor(pool, release, meta, quality) {
    this.pool = pool;
    this.release = release;
    this.metaValue = meta;
    this.quality = quality;
  }

  get meta() {
    return this.metaValue;
  }

  assertRelease() {
    if (!this.release) {
      throw new Error('No data release has been seeded. Run npm run db:seed.');
    }
  }

  async listRoutes() {
    const { rows } = await this.pool.query(`
      SELECT r.route_id, r.name, r.coverage_note,
             d.direction, d.station_count, d.towards
      FROM routes r
      JOIN LATERAL (
        SELECT rs.direction,
               count(*)::int AS station_count,
               (array_agg(st.name ORDER BY rs.station_sequence DESC))[1] AS towards
        FROM route_stations rs
        JOIN stations st ON st.station_id = rs.station_id
        WHERE rs.route_id = r.route_id
        GROUP BY rs.direction
      ) d ON true
      ORDER BY r.route_id, d.direction
    `);

    const byRoute = new Map();
    for (const row of rows) {
      const route = byRoute.get(row.route_id) || {
        routeId: row.route_id,
        name: row.name,
        coverageNote: row.coverage_note,
        stationCount: 0,
        directions: [],
      };
      route.directions.push({
        direction: row.direction,
        towards: row.towards,
        stationCount: row.station_count,
      });
      route.stationCount = Math.max(route.stationCount, row.station_count);
      byRoute.set(row.route_id, route);
    }
    return [...byRoute.values()];
  }

  async getRoute(routeId) {
    const routes = await this.listRoutes();
    return routes.find((route) => route.routeId === routeId);
  }

  async listStations(routeId, direction) {
    const route = await this.getRoute(routeId);
    if (!route) {
      throw new ApiError(404, 'UNKNOWN_ROUTE', `Route '${routeId}' is not in the current data release.`);
    }
    const resolvedDirection = direction || route.directions[0]?.direction;
    if (!route.directions.some((item) => item.direction === resolvedDirection)) {
      throw new ApiError(
        400,
        'INVALID_DIRECTION',
        `Direction '${resolvedDirection}' is not available for route '${routeId}'.`,
        { details: { directions: route.directions.map((item) => item.direction) } },
      );
    }

    const { rows } = await this.pool.query(
      `SELECT rs.station_id, st.name, rs.station_sequence
       FROM route_stations rs
       JOIN stations st ON st.station_id = rs.station_id
       WHERE rs.route_id = $1 AND rs.direction = $2
       ORDER BY rs.station_sequence`,
      [routeId, resolvedDirection],
    );

    return {
      route,
      direction: resolvedDirection,
      stations: rows.map((row) => ({
        stationId: row.station_id,
        name: row.name,
        stationSequence: row.station_sequence,
      })),
    };
  }

  buildFilter({ routeId, direction, serviceDate }) {
    const clauses = ['s.release_id = $1'];
    const params = [this.release.releaseId];
    if (routeId) {
      params.push(routeId);
      clauses.push(`s.route_id = $${params.length}`);
    }
    if (direction) {
      params.push(direction);
      clauses.push(`s.direction = $${params.length}`);
    }
    if (serviceDate) {
      params.push(serviceDate);
      clauses.push(`s.service_date = $${params.length}`);
    }
    return { where: clauses.join(' AND '), params };
  }

  async listServices({ routeId, direction, serviceDate, limit, offset }) {
    const filter = this.buildFilter({ routeId, direction, serviceDate });
    const totalResult = await this.pool.query(
      `SELECT count(*)::int AS total FROM train_services s WHERE ${filter.where}`,
      filter.params,
    );

    const params = [...filter.params, limit, offset];
    const { rows } = await this.pool.query(
      `SELECT ${SERVICE_COLUMNS}
       FROM train_services s
       JOIN data_releases r ON r.release_id = s.release_id
       WHERE ${filter.where}
       ORDER BY s.first_departure, s.service_id
       LIMIT $${params.length - 1} OFFSET $${params.length}`,
      params,
    );

    return { total: totalResult.rows[0].total, items: rows.map(mapService) };
  }

  async servicesFor({ routeId, direction, serviceDate }) {
    const filter = this.buildFilter({ routeId, direction, serviceDate });
    const { rows } = await this.pool.query(
      `SELECT ${SERVICE_COLUMNS}
       FROM train_services s
       JOIN data_releases r ON r.release_id = s.release_id
       WHERE ${filter.where}
       ORDER BY s.first_departure, s.service_id`,
      filter.params,
    );
    return rows.map(mapService);
  }

  async getService(serviceId) {
    const { rows } = await this.pool.query(
      `SELECT ${SERVICE_COLUMNS}
       FROM train_services s
       JOIN data_releases r ON r.release_id = s.release_id
       WHERE s.release_id = $1 AND s.service_id = $2`,
      [this.release.releaseId, serviceId],
    );
    if (rows.length === 0) return undefined;

    const service = mapService(rows[0]);
    const events = await this.pool.query(
      `SELECT e.station_id, st.name, e.station_sequence,
              ${IST_TIMESTAMP('e.scheduled_arrival')} AS scheduled_arrival,
              ${IST_TIMESTAMP('e.scheduled_departure')} AS scheduled_departure,
              e.data_type
       FROM scheduled_events e
       JOIN stations st ON st.station_id = e.station_id
       WHERE e.service_id = $1
       ORDER BY e.station_sequence`,
      [serviceId],
    );

    return {
      ...service,
      events: events.rows.map((row) => ({
        stationId: row.station_id,
        stationName: row.name,
        stationSequence: row.station_sequence,
        scheduledArrival: row.scheduled_arrival,
        scheduledDeparture: row.scheduled_departure,
        dataType: row.data_type,
      })),
    };
  }

  async close() {
    await this.pool.end();
  }
}

export async function createPostgresStore(connectionString) {
  const pool = new Pool({ connectionString, max: 5 });

  const releaseResult = await pool.query(`
    SELECT r.*, s.publisher, s.provenance, s.source_url,
           to_char(s.retrieved_on, 'YYYY-MM-DD') AS retrieved_on,
           s.licence, s.commercial_use, s.geographic_coverage,
           s.time_range, s.granularity, s.actual_or_scheduled,
           s.known_limitations
    FROM data_releases r
    JOIN dataset_sources s ON s.source_id = r.source_id
    ORDER BY r.generated_at DESC, r.created_at DESC
    LIMIT 1
  `);

  if (releaseResult.rowCount === 0) {
    await pool.end();
    throw new Error(
      'No data release found in PostgreSQL. Run npm run db:migrate and npm run db:seed first.',
    );
  }

  const row = releaseResult.rows[0];
  const qualityResult = await pool.query(
    `SELECT status, counts, issues FROM data_quality_reports
     WHERE release_id = $1 ORDER BY created_at DESC LIMIT 1`,
    [row.release_id],
  );
  const quality = qualityResult.rows[0];
  const dates = await pool.query(
    `SELECT DISTINCT to_char(service_date, 'YYYY-MM-DD') AS service_date
     FROM train_services WHERE release_id = $1 ORDER BY service_date`,
    [row.release_id],
  );

  const release = {
    releaseId: row.release_id,
    schemaVersion: row.schema_version,
    generatedAt: row.generated_at.toISOString(),
    dataType: row.data_type,
    isSynthetic: row.is_synthetic,
    timetableVersion: row.timetable_version,
    predictionAvailable: row.prediction_available,
    limitations: row.limitations,
  };

  const meta = {
    releaseId: row.release_id,
    schemaVersion: row.schema_version,
    generatedAt: row.generated_at.toISOString(),
    dataType: row.data_type,
    dataTypeLabel: row.is_synthetic
      ? 'SYNTHETIC scheduled timetable (not observed)'
      : 'Scheduled timetable (not observed)',
    isSynthetic: row.is_synthetic,
    timetableVersion: row.timetable_version,
    serviceDates: dates.rows.map((dateRow) => dateRow.service_date),
    source: {
      sourceId: row.source_id,
      publisher: row.publisher,
      provenance: row.provenance,
      sourceUrl: row.source_url,
      retrievedOn: row.retrieved_on,
      licence: row.licence,
      commercialUse: row.commercial_use,
      geographicCoverage: row.geographic_coverage,
      timeRange: row.time_range,
      granularity: row.granularity,
      actualOrScheduled: row.actual_or_scheduled,
      knownLimitations: row.known_limitations,
    },
    predictionAvailable: row.prediction_available,
    predictionUnavailableReason: row.prediction_unavailable_reason,
    observedEventCount: row.observed_event_count,
    limitations: row.limitations,
    counts: quality?.counts || null,
    qualityStatus: quality?.status || null,
    datasetChecksum: row.dataset_checksum,
  };

  return new PostgresStore(pool, release, meta, quality);
}
