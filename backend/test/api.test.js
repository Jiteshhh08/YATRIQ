import assert from 'node:assert/strict';
import path from 'node:path';
import { after, before, describe, it } from 'node:test';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';

import { config } from '../src/config.js';
import { createApp } from '../src/app.js';
import { loadReleaseFromFile } from '../src/data/releaseStore.js';

const currentDirectory = path.dirname(fileURLToPath(import.meta.url));
const releasePath = path.resolve(currentDirectory, '../../data/processed/timetable_release.json');
const store = loadReleaseFromFile(releasePath);

const silentLogger = { error() {}, warn() {}, log() {} };
const testConfig = {
  ...config,
  mlServiceUrl: 'http://127.0.0.1:9',
  mlTimeoutMs: 300,
  rateLimit: { ...config.rateLimit, disabled: true },
};

let server;
let baseUrl;

before(async () => {
  const app = createApp({ store, appConfig: testConfig, logger: silentLogger });
  server = app.listen(0);
  await once(server, 'listening');
  baseUrl = `http://127.0.0.1:${server.address().port}`;
});

after(async () => {
  if (server) {
    await new Promise((resolve) => server.close(resolve));
  }
});

async function get(pathname) {
  const response = await fetch(`${baseUrl}${pathname}`);
  return { response, body: await response.json() };
}

async function post(pathname, body) {
  const response = await fetch(`${baseUrl}${pathname}`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: typeof body === 'string' ? body : JSON.stringify(body),
  });
  return { response, body: await response.json() };
}

describe('health and metadata', () => {
  it('returns service health', async () => {
    const { response, body } = await get('/health');
    assert.equal(response.status, 200);
    assert.equal(body.status, 'ok');
    assert.equal(body.service, 'yatriq-api');
  });

  it('exposes release provenance and synthetic status', async () => {
    const { response, body } = await get('/api/v1/meta');
    assert.equal(response.status, 200);
    assert.equal(body.isSynthetic, true);
    assert.equal(body.dataType, 'synthetic_scheduled');
    assert.equal(body.predictionAvailable, false);
    assert.equal(body.observedEventCount, 0);
    assert.equal(body.counts.serviceCount, 248);
    assert.match(body.source.licence, /Synthetic/i);
  });
});

describe('network metadata', () => {
  it('lists the demo corridor', async () => {
    const { response, body } = await get('/api/v1/routes');
    assert.equal(response.status, 200);
    assert.equal(body.routes.length, 1);
    assert.equal(body.routes[0].routeId, 'wr-churchgate-andheri');
    assert.match(body.routes[0].coverageNote, /not the full Mumbai suburban network/i);
  });

  it('lists ordered stations for each direction', async () => {
    const down = await get('/api/v1/routes/wr-churchgate-andheri/stations?direction=down');
    assert.equal(down.response.status, 200);
    assert.equal(down.body.stations.length, 16);
    assert.equal(down.body.stations[0].stationId, 'st-churchgate');
    assert.equal(down.body.stations[15].stationId, 'st-andheri');
    assert.equal(down.body.stations[0].stationSequence, 1);

    const up = await get('/api/v1/routes/wr-churchgate-andheri/stations?direction=up');
    assert.equal(up.body.stations[0].stationId, 'st-andheri');
    assert.equal(up.body.stations[15].stationId, 'st-churchgate');
  });

  it('rejects an unknown route with the standard error shape', async () => {
    const { response, body } = await get('/api/v1/routes/missing/stations');
    assert.equal(response.status, 404);
    assert.equal(body.error.code, 'UNKNOWN_ROUTE');
  });

  it('rejects an invalid direction', async () => {
    const { response, body } = await get('/api/v1/routes/wr-churchgate-andheri/stations?direction=sideways');
    assert.equal(response.status, 400);
    assert.equal(body.error.code, 'INVALID_REQUEST');
  });
});

describe('timetable browsing', () => {
  it('paginates services and filters by direction', async () => {
    const firstPage = await get('/api/v1/services');
    assert.equal(firstPage.response.status, 200);
    assert.equal(firstPage.body.pagination.total, 248);
    assert.equal(firstPage.body.services.length, 50);
    assert.equal(firstPage.body.pagination.hasMore, true);
    assert.equal('events' in firstPage.body.services[0], false);

    const down = await get('/api/v1/services?direction=down');
    assert.equal(down.body.pagination.total, 124);
    assert.ok(down.body.services.every((service) => service.direction === 'down'));

    const noMatch = await get('/api/v1/services?serviceDate=2020-01-01');
    assert.equal(noMatch.body.pagination.total, 0);
    assert.deepEqual(noMatch.body.services, []);
  });

  it('rejects malformed pagination values', async () => {
    const { response, body } = await get('/api/v1/services?limit=abc');
    assert.equal(response.status, 400);
    assert.equal(body.error.code, 'INVALID_REQUEST');
  });

  it('returns scheduled events and an explicit empty observed list', async () => {
    const services = await get('/api/v1/services?limit=1');
    const serviceId = services.body.services[0].serviceId;

    const { response, body } = await get(`/api/v1/services/${serviceId}/events`);
    assert.equal(response.status, 200);
    assert.equal(body.events.length, 16);
    assert.deepEqual(body.observedEvents, []);
    assert.equal(body.observedEventCount, 0);
    assert.match(body.notice, /scheduled times only/i);
    assert.equal(body.events[0].dataType, 'synthetic_scheduled');
  });

  it('returns 404 for an unknown service', async () => {
    const { response, body } = await get('/api/v1/services/SYN-WR-DOWN-9999/events');
    assert.equal(response.status, 404);
    assert.equal(body.error.code, 'UNKNOWN_SERVICE');
  });
});

describe('analytics', () => {
  it('summarises scheduled service without claiming reliability', async () => {
    const { response, body } = await get(
      '/api/v1/analytics/schedule?routeId=wr-churchgate-andheri&direction=down',
    );
    assert.equal(response.status, 200);
    assert.equal(body.dataType, 'synthetic_scheduled');
    assert.equal(body.metrics.sampleCount, 124);
    assert.equal(body.metrics.byDirection.down.serviceCount, 124);
    assert.ok(body.metrics.headwayMinutes.medianMinutes >= 7);
    assert.ok(Object.keys(body.metrics.departuresByHour).length > 10);
    assert.equal(body.observedEventCount, 0);
    assert.ok(body.limitations.some((item) => /scheduled timetable only/i.test(item)));
  });

  it('returns an honest empty delay result', async () => {
    const { response, body } = await get('/api/v1/analytics/delays?routeId=wr-churchgate-andheri');
    assert.equal(response.status, 200);
    assert.equal(body.available, false);
    assert.equal(body.sampleCount, 0);
    assert.equal(body.metrics.meanDelay, null);
    assert.equal(body.metrics.medianDelay, null);
    assert.equal(body.metrics.p90Delay, null);
    assert.match(body.reason, /no validated actual-running observations/i);
  });

  it('requires a routeId for delay analytics', async () => {
    const { response, body } = await get('/api/v1/analytics/delays');
    assert.equal(response.status, 400);
    assert.equal(body.error.code, 'INVALID_REQUEST');
  });
});

describe('predictions', () => {
  it('reports an unavailable simulation service without fabricating', async () => {
    const { response, body } = await post('/api/v1/predictions/delay', {
      serviceId: 'SYN-WR-DOWN-0001',
      serviceDate: '2026-12-14',
      targetStationId: 'st-dadar',
    });
    assert.equal(response.status, 503);
    assert.equal(body.error.code, 'ML_SERVICE_UNAVAILABLE');
    assert.match(body.error.message, /No estimate was produced/i);
  });

  it('rejects a station that is not on the service', async () => {
    const { response, body } = await post('/api/v1/predictions/delay', {
      serviceId: 'SYN-WR-DOWN-0001',
      serviceDate: '2026-12-14',
      targetStationId: 'st-virar',
    });
    assert.equal(response.status, 422);
    assert.equal(body.error.code, 'STATION_NOT_ON_SERVICE');
  });

  it('rejects a service date outside the release', async () => {
    const { response, body } = await post('/api/v1/predictions/delay', {
      serviceId: 'SYN-WR-DOWN-0001',
      serviceDate: '2026-12-15',
      targetStationId: 'st-dadar',
    });
    assert.equal(response.status, 422);
    assert.equal(body.error.code, 'UNSUPPORTED_SERVICE_DATE');
  });

  it('rejects malformed JSON', async () => {
    const { response, body } = await post('/api/v1/predictions/delay', '{"serviceId":');
    assert.equal(response.status, 400);
    assert.equal(body.error.code, 'INVALID_JSON');
  });
});

describe('service integration and errors', () => {
  it('reports an unreachable ML service without crashing', async () => {
    const { response, body } = await get('/api/v1/ml/health');
    assert.equal(response.status, 200);
    assert.equal(body.reachable, false);
    assert.ok(body.error);
  });

  it('returns the standard error object for unknown routes', async () => {
    const { response, body } = await get('/api/v1/does-not-exist');
    assert.equal(response.status, 404);
    assert.equal(body.error.code, 'NOT_FOUND');
  });
});

describe('rate limiting', () => {
  it('returns 429 after the configured limit', async () => {
    const limitedApp = createApp({
      store,
      appConfig: {
        ...testConfig,
        rateLimit: { windowMs: 60_000, max: 2, disabled: false },
      },
      logger: silentLogger,
    });
    const limitedServer = limitedApp.listen(0);
    await once(limitedServer, 'listening');
    const limitedUrl = `http://127.0.0.1:${limitedServer.address().port}`;

    try {
      const statuses = [];
      for (let index = 0; index < 3; index += 1) {
        const response = await fetch(`${limitedUrl}/health`);
        statuses.push(response.status);
      }
      assert.deepEqual(statuses, [200, 200, 429]);
    } finally {
      await new Promise((resolve) => limitedServer.close(resolve));
    }
  });
});
