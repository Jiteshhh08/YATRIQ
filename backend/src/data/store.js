import { config } from '../config.js';
import { loadReleaseFromFile } from './releaseStore.js';

let cachedStore = null;

export function getStore() {
  if (!cachedStore) {
    cachedStore = loadReleaseFromFile(config.dataReleasePath);
  }
  return cachedStore;
}

export async function createStore(appConfig = config) {
  if (appConfig.dataSource === 'postgres') {
    const { createPostgresStore } = await import('./postgresStore.js');
    return createPostgresStore(appConfig.databaseUrl);
  }
  return loadReleaseFromFile(appConfig.dataReleasePath);
}

export function resetStoreForTests() {
  cachedStore = null;
}
