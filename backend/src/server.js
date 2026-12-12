import { createApp } from './app.js';
import { config } from './config.js';
import { createStore } from './data/store.js';

let store;

try {
  store = await createStore(config);
} catch (error) {
  console.error(`YATRIQ API failed to start: ${error.message}`);
  process.exit(1);
}

const app = createApp({ store });
const server = app.listen(config.port, () => {
  console.log(`YATRIQ API listening on port ${config.port}`);
  console.log(
    `Data source: ${config.dataSource}; release ${store.release.releaseId} (${store.release.dataType}, synthetic=${store.release.isSynthetic})`,
  );
});

async function shutdown(signal) {
  console.log(`Received ${signal}; closing HTTP server.`);
  server.close(async () => {
    if (typeof store.close === 'function') {
      await store.close();
    }
    process.exit(0);
  });
}

process.on('SIGINT', () => shutdown('SIGINT'));
process.on('SIGTERM', () => shutdown('SIGTERM'));
