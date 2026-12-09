import express from 'express';

import { config } from './config.js';
import { getStore } from './data/store.js';
import { cors, errorHandler, notFound, rateLimit, securityHeaders } from './middleware.js';
import { createApiRouter } from './routes/api.js';

export function createApp({ store = getStore(), appConfig = config, logger = console } = {}) {
  const app = express();
  app.disable('x-powered-by');

  app.use(securityHeaders);
  app.use(cors(appConfig));
  app.use(express.json({ limit: '64kb' }));
  app.use(rateLimit(appConfig.rateLimit, logger));

  app.get('/health', (_request, response) => {
    response.json({
      status: 'ok',
      service: 'yatriq-api',
      timestamp: new Date().toISOString(),
    });
  });

  app.use('/api/v1', createApiRouter({ store, appConfig }));

  app.use(notFound);
  app.use(errorHandler(logger));

  return app;
}
