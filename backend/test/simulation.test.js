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
const store = loadReleaseFromFile(releasePath);
const realStore = new ReleaseStore({
  ...baseRelease,
  releaseId: 'real-release-for-test',
  dataType: 'scheduled',
  isSynthetic: false,
  predictionAvailable: false,
  predictionUnavailableReason:
    'Real delay prediction requires validated observed labels and an evaluated model.',
});

const silentLogger = { error() {}, warn() {}, log() {} };

function simulationResponse(overrides = {}) {
  return {
    predictionStatus: 'simulation',
    mode: 'simulation',
    isSimulation: true,
    isSynthetic: true,
    releaseId: 'synthetic-wr-andheri-v1-2026-12-14',
    simulationId: 'sim-andheri-delay-v1',
    target: {
      serviceId: 'SYN-WR-DOWN-0001',
      serviceDate: '2026-12-14',
      stationId: 'st-dadar',
      stationName: 'Dadar',
      stationSequence: 9,
      scheduledArrival: '2026-12-14T04:35:07+05:30',
    },
    prediction: {
      delayMinutes: 2.8,
      predictedArrival: '2026-12-14T04:37:55+05:30',
    },
    model: {
      name: 'simulation-ridge-delay',
      version: '1.0.0',
      metrics: { maeMinutes: 1.809, rmseMinutes: 2.369, sampleCount: 1110 },
    },
    baselines: { zeroDelayMaeMinutes: 5.375 },
    notice: 'SIMULATION ONLY. Generated delays, not real Mumbai performance.',
    limitations: ['Simulation only.'],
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

async function startApi({ mlServiceUrl, targetStore = store }) {
  const app = createApp({
    store: targetStore,
    appConfig: {
      ...config,
      mlServiceUrl,
      mlTimeoutMs: 500,
      rateLimit: { ...config.rateLimit, disabled: true },
    },
    logger: silentLogger,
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

describe('simulation prediction proxy', () => {
  let stub;
  let api;

  before(async () => {
    stub = await startStub(async (request, response) => {
      if (request.method !== 'POST' || request.url !== '/predict') {
        jsonResponse(response, 404, { error: { code: 'NOT_FOUND', message: 'Not found.' } });
        return;
      }
      for await (const _chunk of request) {
        // Drain the request body.
      }
      jsonResponse(response, 200, simulationResponse());
    });
    api = await startApi({ mlServiceUrl: stub.url });
  });

  after(async () => {
    if (api) await new Promise((resolve) => api.server.close(resolve));
    if (stub) await new Promise((resolve) => stub.server.close(resolve));
  });

  it('returns a labelled simulation estimate for the synthetic release', async () => {
    const response = await fetch(`${api.url}/api/v1/predictions/delay`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(requestBody),
    });
    const body = await response.json();

    assert.equal(response.status, 200);
    assert.equal(body.predictionStatus, 'simulation');
    assert.equal(body.isSimulation, true);
    assert.equal(body.isSynthetic, true);
    assert.equal(body.prediction.delayMinutes, 2.8);
    assert.equal(body.releaseId, 'synthetic-wr-andheri-v1-2026-12-14');
    assert.match(body.notice, /SIMULATION ONLY/);
  });
});

describe('simulation prediction guards', () => {
  it('never applies a simulation model to a real scheduled release', async () => {
    const stub = await startStub((_request, response) => {
      jsonResponse(response, 500, {
        error: { code: 'SHOULD_NOT_BE_CALLED', message: 'Should not be called.' },
      });
    });
    const api = await startApi({ mlServiceUrl: stub.url, targetStore: realStore });

    try {
      const response = await fetch(`${api.url}/api/v1/predictions/delay`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(requestBody),
      });
      const body = await response.json();
      assert.equal(response.status, 503);
      assert.equal(body.error.code, 'PREDICTION_UNAVAILABLE');
      assert.match(body.error.message, /observed labels/i);
    } finally {
      await new Promise((resolve) => api.server.close(resolve));
      await new Promise((resolve) => stub.server.close(resolve));
    }
  });

  it('rejects a model response tied to a different release', async () => {
    const stub = await startStub((_request, response) => {
      jsonResponse(response, 200, simulationResponse({ releaseId: 'different-release' }));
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
      assert.equal(body.error.code, 'MODEL_RELEASE_MISMATCH');
    } finally {
      await new Promise((resolve) => api.server.close(resolve));
      await new Promise((resolve) => stub.server.close(resolve));
    }
  });

  it('passes through a model-side validation error', async () => {
    const stub = await startStub((_request, response) => {
      jsonResponse(response, 422, {
        error: { code: 'STATION_NOT_ON_SERVICE', message: 'Station is not on the service.' },
      });
    });
    const api = await startApi({ mlServiceUrl: stub.url });

    try {
      const response = await fetch(`${api.url}/api/v1/predictions/delay`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(requestBody),
      });
      const body = await response.json();
      assert.equal(response.status, 422);
      assert.equal(body.error.code, 'STATION_NOT_ON_SERVICE');
    } finally {
      await new Promise((resolve) => api.server.close(resolve));
      await new Promise((resolve) => stub.server.close(resolve));
    }
  });
});
