import path from 'node:path';
import { fileURLToPath } from 'node:url';

const currentDirectory = path.dirname(fileURLToPath(import.meta.url));
const repositoryRoot = path.resolve(currentDirectory, '../..');

function numberFromEnv(value, fallback) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

export const config = {
  port: numberFromEnv(process.env.PORT, 3001),
  mlServiceUrl: (process.env.ML_SERVICE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, ''),
  mlTimeoutMs: numberFromEnv(process.env.ML_TIMEOUT_MS, 3000),
  dataSource: process.env.DATA_SOURCE === 'postgres' ? 'postgres' : 'file',
  databaseUrl:
    process.env.DATABASE_URL || 'postgres://yatriq:yatriq_local_dev@127.0.0.1:5432/yatriq',
  dataReleasePath:
    process.env.DATA_RELEASE_PATH ||
    path.join(repositoryRoot, 'data', 'processed', 'timetable_release.json'),
  scenarioReportPath:
    process.env.SCENARIO_REPORT_PATH ||
    path.join(repositoryRoot, 'data', 'processed', 'scenario_report.json'),
  rateLimit: {
    windowMs: numberFromEnv(process.env.RATE_LIMIT_WINDOW_MS, 60_000),
    max: numberFromEnv(process.env.RATE_LIMIT_MAX, 120),
    disabled: process.env.RATE_LIMIT_DISABLED === 'true',
  },
  corsOrigin: process.env.CORS_ORIGIN || '',
};
