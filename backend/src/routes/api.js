import { Router } from 'express';

import { config } from '../config.js';
import { getStore } from '../data/store.js';
import { ApiError } from '../errors.js';
import { parseDirection, parseInteger, parseServiceDate } from '../http/query.js';
import { fetchMlHealth, requestPrediction } from '../services/mlClient.js';
import { summariseSchedule } from '../services/scheduleSummary.js';

export function createApiRouter({ store = getStore(), appConfig = config } = {}) {
  const router = Router();

  router.get('/meta', async (_request, response) => {
    response.json(await store.meta);
  });

  router.get('/routes', async (_request, response) => {
    response.json({
      dataType: (await store.meta).dataType,
      isSynthetic: (await store.meta).isSynthetic,
      routes: await store.listRoutes(),
    });
  });

  router.get('/routes/:routeId/stations', async (request, response) => {
    const direction = parseDirection(request.query.direction);
    const result = await store.listStations(request.params.routeId, direction);
    response.json({
      routeId: result.route.routeId,
      routeName: result.route.name,
      direction: result.direction,
      stationCount: result.stations.length,
      stations: result.stations,
      dataType: (await store.meta).dataType,
    });
  });

  router.get('/services', async (request, response) => {
    const routeId = request.query.routeId;
    if (routeId && !(await store.getRoute(routeId))) {
      throw new ApiError(404, 'UNKNOWN_ROUTE', `Route '${routeId}' is not in the current data release.`);
    }

    const direction = parseDirection(request.query.direction);
    const serviceDate = parseServiceDate(request.query.serviceDate);
    const limit = parseInteger(request.query.limit, 'limit', { fallback: 50, min: 1, max: 200 });
    const offset = parseInteger(request.query.offset, 'offset', { fallback: 0, min: 0, max: 100_000 });
    const result = await store.listServices({ routeId, direction, serviceDate, limit, offset });

    response.json({
      dataType: (await store.meta).dataType,
      filters: { routeId: routeId || null, direction: direction || null, serviceDate: serviceDate || null },
      pagination: {
        total: result.total,
        limit,
        offset,
        returned: result.items.length,
        hasMore: offset + result.items.length < result.total,
      },
      services: result.items,
    });
  });

  router.get('/services/:serviceId/events', async (request, response) => {
    const service = await store.getService(request.params.serviceId);
    if (!service) {
      throw new ApiError(
        404,
        'UNKNOWN_SERVICE',
        `Service '${request.params.serviceId}' is not in the current data release.`,
      );
    }

    response.json({
      serviceId: service.serviceId,
      routeId: service.routeId,
      direction: service.direction,
      towards: service.towards,
      serviceDate: service.serviceDate,
      dataType: service.dataType,
      events: service.events,
      observedEvents: [],
      observedEventCount: 0,
      notice:
        'These are scheduled times only. No actual running observations are available for this service.',
    });
  });

  router.get('/analytics/schedule', async (request, response) => {
    const routes = await store.listRoutes();
    const routeId = request.query.routeId || routes[0]?.routeId;
    if (!(await store.getRoute(routeId))) {
      throw new ApiError(404, 'UNKNOWN_ROUTE', `Route '${routeId}' is not in the current data release.`);
    }

    const direction = parseDirection(request.query.direction);
    const serviceDate = parseServiceDate(request.query.serviceDate);
    const services = await store.servicesFor({ routeId, direction, serviceDate });
    const metrics = summariseSchedule(services);

    response.json({
      routeId,
      direction: direction || null,
      serviceDate: serviceDate || null,
      dataType: (await store.meta).dataType,
      unit: 'minutes',
      observedEventCount: 0,
      metrics,
      limitations: [
        'Scheduled timetable only; these counts describe planned service, not delivered service.',
        'Headways are calculated from scheduled first departures and are not measures of reliability.',
      ],
    });
  });

  router.get('/analytics/delays', async (request, response) => {
    const { routeId } = request.query;
    if (!routeId) {
      throw new ApiError(400, 'INVALID_REQUEST', "Query parameter 'routeId' is required.");
    }
    if (!(await store.getRoute(routeId))) {
      throw new ApiError(404, 'UNKNOWN_ROUTE', `Route '${routeId}' is not in the current data release.`);
    }

    const from = parseServiceDate(request.query.from);
    const to = parseServiceDate(request.query.to);
    if (from && to && from > to) {
      throw new ApiError(400, 'INVALID_REQUEST', "Query parameter 'from' must not be after 'to'.");
    }

    response.json({
      routeId,
      dataType: 'observed',
      available: false,
      sampleCount: 0,
      observedEventCount: 0,
      unit: 'minutes',
      period: { from: from || null, to: to || null },
      metrics: {
        meanDelay: null,
        medianDelay: null,
        p90Delay: null,
      },
      reason:
        'No validated actual-running observations are configured. Delay statistics are withheld rather than estimated from scheduled times.',
    });
  });

  router.get('/ml/health', async (_request, response) => {
    const result = await fetchMlHealth(appConfig);
    response.json(result);
  });

  router.post('/predictions/delay', async (request, response) => {
    const body = request.body;
    if (!body || typeof body !== 'object' || Array.isArray(body)) {
      throw new ApiError(400, 'INVALID_REQUEST', 'Request body must be a JSON object.');
    }

    const serviceId = typeof body.serviceId === 'string' ? body.serviceId.trim() : '';
    const targetStationId = typeof body.targetStationId === 'string' ? body.targetStationId.trim() : '';
    if (!serviceId) {
      throw new ApiError(400, 'INVALID_REQUEST', "Field 'serviceId' must be a non-empty string.");
    }
    if (!targetStationId) {
      throw new ApiError(400, 'INVALID_REQUEST', "Field 'targetStationId' must be a non-empty string.");
    }

    const service = await store.getService(serviceId);
    if (!service) {
      throw new ApiError(404, 'UNKNOWN_SERVICE', `Service '${serviceId}' is not in the current data release.`);
    }

    if (body.serviceDate !== undefined) {
      if (typeof body.serviceDate !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(body.serviceDate)) {
        throw new ApiError(400, 'INVALID_REQUEST', "Field 'serviceDate' must use YYYY-MM-DD.");
      }
      if (body.serviceDate !== service.serviceDate) {
        throw new ApiError(
          422,
          'UNSUPPORTED_SERVICE_DATE',
          `Service '${serviceId}' is only available for ${service.serviceDate}.`,
        );
      }
    }

    if (body.observedContext !== undefined) {
      if (
        !body.observedContext ||
        typeof body.observedContext !== 'object' ||
        Array.isArray(body.observedContext)
      ) {
        throw new ApiError(400, 'INVALID_REQUEST', "Field 'observedContext' must be an object.");
      }
      const previousDelay = body.observedContext.previousStationDelayMinutes;
      if (previousDelay !== undefined && !Number.isFinite(previousDelay)) {
        throw new ApiError(
          400,
          'INVALID_REQUEST',
          "Field 'observedContext.previousStationDelayMinutes' must be a number.",
        );
      }
    }

    if (!service.events.some((event) => event.stationId === targetStationId)) {
      throw new ApiError(
        422,
        'STATION_NOT_ON_SERVICE',
        `Station '${targetStationId}' is not part of service '${serviceId}'.`,
      );
    }

    // Real-world prediction remains unavailable. Simulation predictions are
    // permitted only for the labelled synthetic release, and their response is
    // always marked isSimulation. A real timetable release is never used.
    const meta = await store.meta;
    if (meta.isSynthetic !== true) {
      throw new ApiError(
        503,
        'PREDICTION_UNAVAILABLE',
        meta.predictionUnavailableReason ||
          'Real delay prediction requires validated observed labels and an evaluated model.',
        { expose: true },
      );
    }

    const payload = {
      serviceId,
      serviceDate: body.serviceDate || service.serviceDate,
      targetStationId,
      ...(body.observedContext !== undefined
        ? { observedContext: body.observedContext }
        : {}),
    };

    let result;
    try {
      result = await requestPrediction(appConfig, payload);
    } catch (error) {
      throw new ApiError(
        503,
        'ML_SERVICE_UNAVAILABLE',
        'The simulation model service is unreachable. No estimate was produced.',
        { expose: true, details: { reason: error.message } },
      );
    }

    if (!result.ok) {
      const code = result.body?.error?.code || 'PREDICTION_UNAVAILABLE';
      const message =
        result.body?.error?.message ||
        result.body?.reason ||
        'The simulation model did not produce an estimate.';
      throw new ApiError(
        result.status >= 400 && result.status < 600 ? result.status : 503,
        code,
        message,
        { expose: true },
      );
    }

    if (result.body?.isSimulation !== true || result.body?.mode !== 'simulation') {
      throw new ApiError(
        503,
        'PREDICTION_UNAVAILABLE',
        'The model service did not return a labelled simulation response.',
        { expose: true },
      );
    }

    if (result.body?.releaseId !== meta.releaseId) {
      throw new ApiError(
        503,
        'MODEL_RELEASE_MISMATCH',
        'The simulation model was trained for a different data release.',
        { expose: true },
      );
    }

    response.json({
      ...result.body,
      releaseId: meta.releaseId,
      dataType: meta.dataType,
      isSynthetic: true,
      isSimulation: true,
    });
  });

  return router;
}
