import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { Client } from 'pg';

const currentDirectory = path.dirname(fileURLToPath(import.meta.url));
const repositoryRoot = path.resolve(currentDirectory, '../..');
const defaultDatabaseUrl = 'postgres://yatriq:yatriq_local_dev@127.0.0.1:5432/yatriq';

function argValue(name) {
  const index = process.argv.indexOf(name);
  return index === -1 ? undefined : process.argv[index + 1];
}

const databaseUrl = process.env.DATABASE_URL || defaultDatabaseUrl;
const releasePath = path.resolve(
  argValue('--release') ||
    process.env.DATA_RELEASE_PATH ||
    path.join(repositoryRoot, 'data', 'processed', 'timetable_release.json'),
);

function chunks(items, size) {
  const output = [];
  for (let index = 0; index < items.length; index += size) {
    output.push(items.slice(index, index + size));
  }
  return output;
}

async function main() {
  const release = JSON.parse(fs.readFileSync(releasePath, 'utf8'));
  if (!release.releaseId || !Array.isArray(release.services) || !Array.isArray(release.routes)) {
    throw new Error(`Release at '${releasePath}' is missing required fields.`);
  }

  const client = new Client({ connectionString: databaseUrl });
  await client.connect();

  try {
    await client.query('BEGIN');

    await client.query('DELETE FROM data_releases WHERE release_id = $1', [release.releaseId]);

    await client.query(
      `INSERT INTO dataset_sources (
         source_id, publisher, provenance, source_url, retrieved_on, licence,
         commercial_use, geographic_coverage, time_range, granularity,
         actual_or_scheduled, known_limitations
       ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)
       ON CONFLICT (source_id) DO UPDATE SET
         publisher = EXCLUDED.publisher,
         provenance = EXCLUDED.provenance,
         source_url = EXCLUDED.source_url,
         retrieved_on = EXCLUDED.retrieved_on,
         licence = EXCLUDED.licence,
         commercial_use = EXCLUDED.commercial_use,
         geographic_coverage = EXCLUDED.geographic_coverage,
         time_range = EXCLUDED.time_range,
         granularity = EXCLUDED.granularity,
         actual_or_scheduled = EXCLUDED.actual_or_scheduled,
         known_limitations = EXCLUDED.known_limitations`,
      [
        release.source.sourceId,
        release.source.publisher,
        release.source.provenance,
        release.source.sourceUrl || null,
        release.source.retrievedOn || null,
        release.source.licence,
        release.source.commercialUse || null,
        release.source.geographicCoverage,
        release.source.timeRange,
        release.source.granularity,
        release.source.actualOrScheduled,
        JSON.stringify(release.source.knownLimitations || []),
      ],
    );

    await client.query(
      `INSERT INTO data_releases (
         release_id, schema_version, data_type, is_synthetic, timetable_version,
         generated_at, source_id, prediction_available, prediction_unavailable_reason,
         observed_event_count, limitations, dataset_checksum, quality_status
       ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)`,
      [
        release.releaseId,
        release.schemaVersion,
        release.dataType,
        release.isSynthetic,
        release.timetableVersion,
        release.generatedAt,
        release.source.sourceId,
        release.predictionAvailable,
        release.predictionUnavailableReason || null,
        release.observedEventCount,
        JSON.stringify(release.limitations),
        release.quality.datasetChecksum,
        release.quality.status === 'passed_with_warnings' ? 'passed_with_warnings' : 'passed',
      ],
    );

    for (const route of release.routes) {
      await client.query(
        `INSERT INTO routes (route_id, name, coverage_note) VALUES ($1,$2,$3)
         ON CONFLICT (route_id) DO UPDATE SET name = EXCLUDED.name, coverage_note = EXCLUDED.coverage_note`,
        [route.routeId, route.name, route.coverageNote || null],
      );
    }

    for (const station of release.stations) {
      await client.query(
        `INSERT INTO stations (station_id, name) VALUES ($1,$2)
         ON CONFLICT (station_id) DO UPDATE SET name = EXCLUDED.name`,
        [station.stationId, station.name],
      );
    }

    const routeIds = release.routes.map((route) => route.routeId);
    await client.query('DELETE FROM route_stations WHERE route_id = ANY($1::text[])', [routeIds]);

    for (const entry of release.routeStations) {
      await client.query(
        `INSERT INTO route_stations (route_id, direction, station_id, station_sequence)
         VALUES ($1,$2,$3,$4)`,
        [entry.routeId, entry.direction, entry.stationId, entry.stationSequence],
      );
    }

    for (const service of release.services) {
      await client.query(
        `INSERT INTO train_services (
           service_id, release_id, route_id, direction, towards, service_date,
           data_type, origin_station_id, destination_station_id, first_departure,
           last_arrival, duration_minutes, station_count
         ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)`,
        [
          service.serviceId,
          release.releaseId,
          service.routeId,
          service.direction,
          service.towards,
          service.serviceDate,
          service.dataType,
          service.originStationId,
          service.destinationStationId,
          service.firstDeparture,
          service.lastArrival,
          service.durationMinutes,
          service.stationCount,
        ],
      );
    }

    const events = release.services.flatMap((service) =>
      service.events.map((event) => ({
        serviceId: service.serviceId,
        stationId: event.stationId,
        stationSequence: event.stationSequence,
        scheduledArrival: event.scheduledArrival,
        scheduledDeparture: event.scheduledDeparture,
        dataType: event.dataType,
      })),
    );

    for (const batch of chunks(events, 400)) {
      const values = [];
      const placeholders = batch.map((event, index) => {
        const base = index * 6;
        values.push(
          event.serviceId,
          event.stationId,
          event.stationSequence,
          event.scheduledArrival,
          event.scheduledDeparture,
          event.dataType,
        );
        return `($${base + 1},$${base + 2},$${base + 3},$${base + 4},$${base + 5},$${base + 6})`;
      });
      await client.query(
        `INSERT INTO scheduled_events (
           service_id, station_id, station_sequence, scheduled_arrival,
           scheduled_departure, data_type
         ) VALUES ${placeholders.join(',')}`,
        values,
      );
    }

    await client.query(
      `INSERT INTO data_quality_reports (release_id, status, counts, issues)
       VALUES ($1,$2,$3,$4)`,
      [
        release.releaseId,
        release.quality.status,
        JSON.stringify(release.quality.counts),
        JSON.stringify(release.quality.issues || { errors: [], warnings: [] }),
      ],
    );

    const serviceCount = await client.query(
      'SELECT count(*)::int AS count FROM train_services WHERE release_id = $1',
      [release.releaseId],
    );
    const eventCount = await client.query(
      `SELECT count(*)::int AS count FROM scheduled_events e
       JOIN train_services s ON s.service_id = e.service_id
       WHERE s.release_id = $1`,
      [release.releaseId],
    );

    if (serviceCount.rows[0].count !== release.quality.counts.serviceCount) {
      throw new Error(
        `Seeded ${serviceCount.rows[0].count} services but the release declares ${release.quality.counts.serviceCount}.`,
      );
    }
    if (eventCount.rows[0].count !== release.quality.counts.rowCount) {
      throw new Error(
        `Seeded ${eventCount.rows[0].count} events but the release declares ${release.quality.counts.rowCount}.`,
      );
    }

    await client.query('COMMIT');
    console.log(
      `Seeded ${release.releaseId}: ${serviceCount.rows[0].count} services, ${eventCount.rows[0].count} scheduled events.`,
    );
  } catch (error) {
    await client.query('ROLLBACK');
    throw error;
  } finally {
    await client.end();
  }
}

main().catch((error) => {
  console.error(`Seeding failed: ${error.message}`);
  process.exitCode = 1;
});
