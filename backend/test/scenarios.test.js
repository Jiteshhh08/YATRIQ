import assert from 'node:assert/strict';
import fs from 'node:fs';
import { once } from 'node:events';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { after, before, describe, it } from 'node:test';

import { createApp } from '../src/app.js';
import { config } from '../src/config.js';
import { ReleaseStore, loadReleaseFromFile } from '../src/data/releaseStore.js';

const currentDirectory = path.dirname(fileURLToPath(import.meta.url));
const releasePath = path.resolve(currentDirectory, '../../data/processed/timetable_release.json');
const scenarioPath = path.resolve(currentDirectory, '../../data/processed/scenario_report.json');
const baseRelease = JSON.parse(fs.readFileSync(releasePath, 'utf8'));
const syntheticStore = loadReleaseFromFile(releasePath);
const scheduledStore = new ReleaseStore({
  ...baseRelease,
  releaseId: 'test-scheduled-release',
  dataType: 'scheduled',
  dataTypeLabel: 'SCHEDULED timetable (not observed)',
  isSynthetic: false,
});

async function startApi({ targetStore = syntheticStore, scenarioReportPath = scenarioPath } = {}) {
  const app = createApp({
    store: targetStore,
    appConfig: {
      ...config,
      scenarioReportPath,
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

describe('scenario analytics', () => {
  let api;

  before(async () => {
    api = await startApi();
  });

  after(async () => {
    if (api) await new Promise((resolve) => api.server.close(resolve));
  });

  it('serves the labelled what-if report for the synthetic release', async () => {
    const response = await fetch(
      `${api.url}/api/v1/analytics/scenarios?routeId=wr-churchgate-andheri`,
    );
    const body = await response.json();

    assert.equal(response.status, 200);
    assert.equal(body.available, true);
    assert.equal(body.dataType, 'synthetic_scenario');
    assert.equal(body.isSynthetic, true);
    assert.equal(body.isSimulation, true);
    assert.equal(body.releaseId, syntheticStore.release.releaseId);
    assert.match(body.notice, /not an observed delay record/i);
    assert.deepEqual(
      body.scenarios.map((scenario) => scenario.scenarioId),
      ['baseline', 'minor-incident', 'major-incident'],
    );
    assert.ok(body.scenarios[0].summary.arrivalCount > 0);
  });

  it('reports unavailable for a real scheduled release', async () => {
    const scheduledApi = await startApi({ targetStore: scheduledStore });
    try {
      const response = await fetch(
        `${scheduledApi.url}/api/v1/analytics/scenarios?routeId=wr-churchgate-andheri`,
      );
      const body = await response.json();
      assert.equal(response.status, 200);
      assert.equal(body.available, false);
      assert.equal(body.isSimulation, false);
      assert.match(body.reason, /labelled synthetic release/i);
    } finally {
      await new Promise((resolve) => scheduledApi.server.close(resolve));
    }
  });

  it('refuses a report generated for a different release', async () => {
    const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'yatriq-scenario-'));
    const mismatchedPath = path.join(directory, 'scenario_report.json');
    fs.writeFileSync(
      mismatchedPath,
      JSON.stringify({ ...JSON.parse(fs.readFileSync(scenarioPath, 'utf8')), releaseId: 'other' }),
    );
    const mismatchedApi = await startApi({ scenarioReportPath: mismatchedPath });
    try {
      const response = await fetch(
        `${mismatchedApi.url}/api/v1/analytics/scenarios?routeId=wr-churchgate-andheri`,
      );
      const body = await response.json();
      assert.equal(body.available, false);
      assert.match(body.reason, /different data release/i);
    } finally {
      await new Promise((resolve) => mismatchedApi.server.close(resolve));
      fs.rmSync(directory, { recursive: true, force: true });
    }
  });
});
