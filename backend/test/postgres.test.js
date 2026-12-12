import assert from 'node:assert/strict';
import { after, before, describe, it } from 'node:test';
import { once } from 'node:events';

import { config } from '../src/config.js';
import { createApp } from '../src/app.js';
import { createPostgresStore } from '../src/data/postgresStore.js';

const databaseUrl = process.env.TEST_DATABASE_URL;
const skipReason = databaseUrl
  ? false
  : 'Set TEST_DATABASE_URL to run PostgreSQL integration tests (requires npm run db:migrate and db:seed).';

const silentLogger = { error() {}, warn() {}, log() {} };

describe('PostgreSQL-backed API', { skip: skipReason }, () => {
  let store;
  let server;
  let baseUrl;

  before(async () => {
    store = await createPostgresStore(databaseUrl);
    const appConfig = {
      ...config,
      mlServiceUrl: 'http://127.0.0.1:9',
      mlTimeoutMs: 300,
      rateLimit: { ...config.rateLimit, disabled: true },
    };
    const app = createApp({ store, appConfig, logger: silentLogger });
    server = app.listen(0);
    await once(server, 'listening');
    baseUrl = `http://127.0.0.1:${server.address().port}`;
  });

  after(async () => {
    if (server) {
      await new Promise((resolve) => server.close(resolve));
    }
    if (store) {
      await store.close();
    }
  });

  it('serves the seeded release metadata', async () => {
    const response = await fetch(`${baseUrl}/api/v1/meta`);
    const body = await response.json();
    assert.equal(response.status, 200);
    assert.equal(body.releaseId, 'synthetic-wr-andheri-v1-2026-12-14');
    assert.equal(body.isSynthetic, true);
    assert.equal(body.counts.serviceCount, 248);
    assert.equal(body.counts.observedEventCount, 0);
  });

  it('lists the same station order as the release file', async () => {
    const response = await fetch(
      `${baseUrl}/api/v1/routes/wr-churchgate-andheri/stations?direction=down`,
    );
    const body = await response.json();
    assert.equal(response.status, 200);
    assert.equal(body.stations.length, 16);
    assert.equal(body.stations[0].stationId, 'st-churchgate');
    assert.equal(body.stations[15].stationId, 'st-andheri');
  });

  it('paginates and filters seeded services', async () => {
    const response = await fetch(`${baseUrl}/api/v1/services?direction=down&limit=10`);
    const body = await response.json();
    assert.equal(response.status, 200);
    assert.equal(body.pagination.total, 124);
    assert.equal(body.services.length, 10);
    assert.ok(body.services.every((service) => service.direction === 'down'));
  });

  it('returns seeded scheduled events with no observed values', async () => {
    const services = await (await fetch(`${baseUrl}/api/v1/services?limit=1`)).json();
    const response = await fetch(
      `${baseUrl}/api/v1/services/${services.services[0].serviceId}/events`,
    );
    const body = await response.json();
    assert.equal(response.status, 200);
    assert.equal(body.events.length, 16);
    assert.deepEqual(body.observedEvents, []);
  });

  it('computes the same scheduled summary', async () => {
    const response = await fetch(
      `${baseUrl}/api/v1/analytics/schedule?routeId=wr-churchgate-andheri&direction=down`,
    );
    const body = await response.json();
    assert.equal(response.status, 200);
    assert.equal(body.metrics.sampleCount, 124);
    assert.ok(body.metrics.headwayMinutes.medianMinutes >= 7);
  });

  it('still refuses to predict', async () => {
    const response = await fetch(`${baseUrl}/api/v1/predictions/delay`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        serviceId: 'SYN-WR-DOWN-0001',
        serviceDate: '2026-12-14',
        targetStationId: 'st-dadar',
      }),
    });
    const body = await response.json();
    assert.equal(response.status, 503);
    assert.equal(body.error.code, 'PREDICTION_UNAVAILABLE');
  });
});
