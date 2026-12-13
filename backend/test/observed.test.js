import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import { once } from 'node:events';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { after, before, describe, it } from 'node:test';

import { createApp } from '../src/app.js';
import { config } from '../src/config.js';
import { ReleaseStore, loadReleaseFromFile } from '../src/data/releaseStore.js';

const currentDirectory = path.dirname(fileURLToPath(import.meta.url));
const releasePath = path.resolve(currentDirectory, '../../data/processed/timetable_release.json');
const baseRelease = JSON.parse(fs.readFileSync(releasePath, 'utf8'));
const scheduledStore = loadReleaseFromFile(releasePath);

function observedRelease({ predictionAvailable = true, predictionMode = 'observed_historical' } = {}) {
  const services = baseRelease.services.map((service) => {
    if (service.serviceId !== 'SYN-WR-DOWN-0001') return service;
    return {
      ...service,
      dataType: 'observed',
      observedEventCount: 2,
      events: service.events.map((event) => {
        if (event.stationId === 'st-marine-lines') {
          return {
            ...event,
            dataType: 'observed',
            observedArrival: '2026-12-14T04:14:07+05:30',
            observedDelayMinutes: 2,
            observedReported: true,
          };
        }
        if (event.stationId === 'st-dadar') {
          return {
            ...event,
            dataType: 'observed',
            observedArrival: '2026-12-14T04:39:07+05:30',
            observedDelayMinutes: 4,
            observedReported: true,
          };
        }
        return { ...event, dataType: 'observed' };
      }),
    };
  });

  return new ReleaseStore({
    ...baseRelease,
    releaseId: 'whereismytrain-test-holdout',
    dataType: 'observed',
    dataTypeLabel: 'Third-party observed running (historical, not live)',
    isSynthetic: false,
    predictionAvailable,
    predictionUnavailableReason: predictionAvailable
      ? null
      : 'Observed prediction is disabled without an evaluated model.',
    predictionMode,
    predictionNotice: 'Retrospective historical estimate on a closed holdout.',
    predictionModel: { name: 'observed-median-delay', version: '1.0.0' },
    observedEventCount: 2,
    services,
  });
}

const observedStore = observedRelease();

function observedResponse(overrides = {}) {
  return {
    predictionStatus: 'observed_historical',
    mode: 'observed_historical',
    isSimulation: false,
    isSynthetic: false,
    isObserved: true,
    releaseId: 'whereismytrain-test-holdout',
    target: {
      serviceId: 'SYN-WR-DOWN-0001',
      serviceDate: '2026-12-14',
      stationId: 'st-dadar',
      stationName: 'Dadar',
      stationSequence: 9,
      scheduledArrival: '2026-12-14T04:35:07+05:30',
    },
    prediction: {
      delayMinutes: 3.1,
      predictedArrival: '2026-12-14T04:38:13+05:30',
    },
    model: {
      name: 'observed-median-delay',
      version: '1.0.0',
      metrics: { maeMinutes: 2.559, rmseMinutes: 5.276, sampleCount: 1638 },
      baselines: { zeroDelay: 2.987, stationPeakMedian: 2.617 },
      improvement: { maeMinutes: 0.058, percent: 2.22 },
    },
    notice: 'RETROSPECTIVE HISTORICAL ESTIMATE. Not live.',
    limitations: ['Third-party historical data, not an official railway record.'],
    ...overrides,
  };
}

async function startStub(handler) {
  const server = http.createServer(handler);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  return {
    server,
    url: `http://127.0.0.1:${server.address().port}`,
  };
}

function jsonResponse(response, status, body) {
  response.writeHead(status, { 'content-type': 'application/json' });
  response.end(JSON.stringify(body));
}

async function startApi({ mlServiceUrl, targetStore = observedStore }) {
  const app = createApp({
    store: targetStore,
    appConfig: {
      ...config,
      mlServiceUrl,
      mlTimeoutMs: 500,
      rateLimit: { ...config.rateLimit, disabled: true },
    },
    logger: { error() {}, warn() {}, log() {} },
  });
  const server = app.listen(0);
  await once(server, 'listening');
  return {
    server,
    url: `http://127.0.0.1:${server.address().port}`,
  };
}

const requestBody = {
  serviceId: 'SYN-WR-DOWN-0001',
  serviceDate: '2026-12-14',
  targetStationId: 'st-dadar',
};

describe('observed prediction proxy', () => {
  let stub;
  let api;

  before(async () => {
    stub = await startStub(async (request, response) => {
      for await (const _chunk of request) {
        // Drain the request body.
      }
      jsonResponse(response, 200, observedResponse());
    });
    api = await startApi({ mlServiceUrl: stub.url });
  });

  after(async () => {
    if (api) await new Promise((resolve) => api.server.close(resolve));
    if (stub) await new Promise((resolve) => stub.server.close(resolve));
  });

  it('returns a labelled observed-historical estimate', async () => {
    const response = await fetch(`${api.url}/api/v1/predictions/delay`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(requestBody),
    });
    const body = await response.json();

    assert.equal(response.status, 200);
    assert.equal(body.predictionStatus, 'observed_historical');
    assert.equal(body.mode, 'observed_historical');
    assert.equal(body.isSimulation, false);
    assert.equal(body.isSynthetic, false);
    assert.equal(body.dataType, 'observed');
    assert.equal(body.prediction.delayMinutes, 3.1);
    assert.equal(body.releaseId, 'whereismytrain-test-holdout');
  });
});

describe('observed prediction guards', () => {
  it('refuses to predict when the release has prediction disabled', async () => {
    const stub = await startStub((_request, response) => {
      jsonResponse(response, 500, {
        error: { code: 'SHOULD_NOT_BE_CALLED', message: 'Should not be called.' },
      });
    });
    const api = await startApi({
      mlServiceUrl: stub.url,
      targetStore: observedRelease({ predictionAvailable: false }),
    });

    try {
      const response = await fetch(`${api.url}/api/v1/predictions/delay`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(requestBody),
      });
      const body = await response.json();
      assert.equal(response.status, 503);
      assert.equal(body.error.code, 'PREDICTION_UNAVAILABLE');
    } finally {
      await new Promise((resolve) => api.server.close(resolve));
      await new Promise((resolve) => stub.server.close(resolve));
    }
  });

  it('rejects an observed model response that claims to be a simulation', async () => {
    const stub = await startStub((_request, response) => {
      jsonResponse(
        response,
        200,
        observedResponse({ isSimulation: true, isSynthetic: true, mode: 'simulation' }),
      );
    });
    const api = await startApi({ mlServiceUrl: stub.url });

    try {
      const response = await fetch(`${api.url}/api/v1/predictions/delay`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(requestBody),
      });
      const body = await response.json();
      assert.equal(response.status, 503);
      assert.equal(body.error.code, 'PREDICTION_UNAVAILABLE');
    } finally {
      await new Promise((resolve) => api.server.close(resolve));
      await new Promise((resolve) => stub.server.close(resolve));
    }
  });
});

describe('observed release endpoints', () => {
  let api;

  before(async () => {
    api = await startApi({ mlServiceUrl: 'http://127.0.0.1:9' });
  });

  after(async () => {
    if (api) await new Promise((resolve) => api.server.close(resolve));
  });

  it('exposes observed events separately from scheduled events', async () => {
    const response = await fetch(`${api.url}/api/v1/services/SYN-WR-DOWN-0001/events`);
    const body = await response.json();

    assert.equal(response.status, 200);
    assert.equal(body.dataType, 'observed');
    assert.equal(body.observedEventCount, 2);
    assert.equal(body.observedEvents.length, 2);
    assert.equal(body.observedEvents[0].observedDelayMinutes, 2);
    assert.match(body.notice, /absence of evidence|no report/i);
    assert.equal(body.events.length > body.observedEvents.length, true);
  });

  it('reports observed delay statistics instead of an empty result', async () => {
    const response = await fetch(
      `${api.url}/api/v1/analytics/delays?routeId=wr-churchgate-andheri`,
    );
    const body = await response.json();

    assert.equal(response.status, 200);
    assert.equal(body.available, true);
    assert.equal(body.sampleCount, 2);
    assert.equal(body.metrics.medianDelay, 3);
    assert.equal(body.byDirection.down.sampleCount, 2);
    assert.equal(body.byStation[0].stationId, 'st-marine-lines');
    assert.match(body.coverageNote, /not treated as on-time/i);

    assert.equal(body.byHour.length, 1);
    assert.equal(body.byHour[0].hour, '04');
    assert.equal(body.byHour[0].sampleCount, 2);
    assert.equal(body.coverage.observedEvents, 2);
    assert.ok(body.coverage.comparableScheduledEvents > 2);
    assert.ok(body.coverage.percent > 0 && body.coverage.percent < 100);
  });

  it('counts observed events in the schedule summary', async () => {
    const response = await fetch(
      `${api.url}/api/v1/analytics/schedule?routeId=wr-churchgate-andheri`,
    );
    const body = await response.json();

    assert.equal(response.status, 200);
    assert.equal(body.dataType, 'observed');
    assert.equal(body.observedEventCount, 2);
    assert.ok(body.metrics.sampleCount > 0);
    assert.ok(body.metrics.byDirection.down.serviceCount > 0);
  });
});

describe('scheduled release keeps observed endpoints unavailable', () => {
  let api;

  before(async () => {
    api = await startApi({ mlServiceUrl: 'http://127.0.0.1:9', targetStore: scheduledStore });
  });

  after(async () => {
    if (api) await new Promise((resolve) => api.server.close(resolve));
  });

  it('does not claim observed events on a scheduled release', async () => {
    const response = await fetch(`${api.url}/api/v1/services/SYN-WR-DOWN-0001/events`);
    const body = await response.json();

    assert.equal(body.observedEventCount, 0);
    assert.deepEqual(body.observedEvents, []);
    assert.match(body.notice, /scheduled times only/i);
  });

  it('keeps delay analytics unavailable', async () => {
    const response = await fetch(
      `${api.url}/api/v1/analytics/delays?routeId=wr-churchgate-andheri`,
    );
    const body = await response.json();

    assert.equal(body.available, false);
    assert.equal(body.sampleCount, 0);
    assert.deepEqual(body.byHour, []);
    assert.deepEqual(body.byStation, []);
    assert.equal(body.coverage.observedEvents, 0);
    assert.equal(body.coverage.percent, null);
    assert.match(body.reason, /withheld/i);
  });
});
