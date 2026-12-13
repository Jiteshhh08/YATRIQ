import fs from 'node:fs';

import { Router } from 'express';

import { config } from '../config.js';
import { getStore } from '../data/store.js';
import { ApiError } from '../errors.js';
import { parseDirection, parseInteger, parseServiceDate } from '../http/query.js';
import { fetchMlHealth, requestPrediction } from '../services/mlClient.js';
import { summariseSchedule } from '../services/scheduleSummary.js';

export function createApiRouter({ store = getStore(), appConfig = config } = {}) {
  const router = Router();

  function observedEventsFor(service) {
    return (service.events || [])
      .filter(
        (event) =>
          event.observedDelayMinutes !== null &&
          event.observedDelayMinutes !== undefined &&
          Number.isFinite(Number(event.observedDelayMinutes)),
      )
      .map((event) => ({
        stationId: event.stationId,
        stationName: event.stationName,
        stationSequence: event.stationSequence,
        observedArrival: event.observedArrival || null,
        observedDelayMinutes: Number(event.observedDelayMinutes),
      }));
  }

  function percentile(sortedValues, fraction) {
    if (sortedValues.length === 0) return null;
    const index = Math.min(
      sortedValues.length - 1,
      Math.max(0, Math.ceil(fraction * sortedValues.length) - 1),
    );
    return sortedValues[index];
  }

  function observedDelayStats({ routeId, from, to }) {
    const values = [];
    const byDirection = { down: [], up: [] };
    const byStation = new Map();
    const byHour = new Map();
    let comparableScheduledEvents = 0;
    for (const service of store.services) {
      if (routeId && service.routeId !== routeId) continue;
      if (from && service.serviceDate < from) continue;
      if (to && service.serviceDate > to) continue;
      for (const event of service.events || []) {
        // Only arrival events can carry an arrival-delay observation. The origin
        // stop has no scheduled arrival and is excluded from the denominator.
        if (event.scheduledArrival) comparableScheduledEvents += 1;
        const value = Number(event.observedDelayMinutes);
        if (event.observedDelayMinutes === null || event.observedDelayMinutes === undefined) continue;
        if (!Number.isFinite(value)) continue;
        values.push(value);
        if (byDirection[service.direction]) byDirection[service.direction].push(value);
        const station = byStation.get(event.stationId) || { name: event.stationName, values: [] };
        station.values.push(value);
        byStation.set(event.stationId, station);
        const timestamp = event.scheduledArrival || event.scheduledDeparture;
        if (timestamp) {
          const hour = timestamp.slice(11, 13);
          const hourValues = byHour.get(hour) || [];
          hourValues.push(value);
          byHour.set(hour, hourValues);
        }
      }
    }
    const sorted = [...values].sort((left, right) => left - right);
    const summarise = (items) => {
      const ordered = [...items].sort((left, right) => left - right);
      return {
        sampleCount: ordered.length,
        meanDelay: ordered.length
          ? Math.round((ordered.reduce((total, value) => total + value, 0) / ordered.length) * 10) / 10
          : null,
        medianDelay: ordered.length
          ? Math.round(statisticsMedian(ordered) * 10) / 10
          : null,
        p90Delay: ordered.length ? Math.round(percentile(ordered, 0.9) * 10) / 10 : null,
      };
    };
    return {
      ...summarise(values),
      comparableScheduledEvents,
      coveragePercent:
        comparableScheduledEvents > 0
          ? Math.round((values.length / comparableScheduledEvents) * 10_000) / 100
          : null,
      byDirection: {
        down: summarise(byDirection.down),
        up: summarise(byDirection.up),
      },
      byStation: [...byStation.entries()]
        .map(([stationId, station]) => ({ stationId, stationName: station.name, ...summarise(station.values) }))
        .sort((left, right) => right.sampleCount - left.sampleCount),
      byHour: [...byHour.entries()]
        .map(([hour, hourValues]) => ({ hour, ...summarise(hourValues) }))
        .sort((left, right) => left.hour.localeCompare(right.hour)),
      rawValues: sorted,
    };
  }

  function statisticsMedian(sortedValues) {
    if (sortedValues.length === 0) return null;
    const middle = Math.floor(sortedValues.length / 2);
    if (sortedValues.length % 2 === 1) return sortedValues[middle];
    return (sortedValues[middle - 1] + sortedValues[middle]) / 2;
  }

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

    const meta = await store.meta;
    const observedEvents = observedEventsFor(service);
    const hasObserved = observedEvents.length > 0;

    response.json({
      serviceId: service.serviceId,
      routeId: service.routeId,
      direction: service.direction,
      towards: service.towards,
      serviceDate: service.serviceDate,
      dataType: service.dataType || meta.dataType,
      events: service.events,
      observedEvents,
      observedEventCount: observedEvents.length,
      notice: hasObserved
        ? 'Observed arrivals are third-party historical records. Missing observed values mean no report was available, not that the train was on time.'
        : 'These are scheduled times only. No actual running observations are available for this service.',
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
    const meta = await store.meta;
    const observedEventCount = services.reduce(
      (total, service) => total + (service.observedEventCount || 0),
      0,
    );

    response.json({
      routeId,
      direction: direction || null,
      serviceDate: serviceDate || null,
      dataType: meta.dataType,
      unit: 'minutes',
      observedEventCount,
      metrics,
      limitations:
        meta.dataType === 'observed'
          ? [
              'Scheduled counts describe the planned timetable, not delivered service.',
              'Observed arrival coverage is partial and uneven across stations; see the methodology panel.',
              'Headways are calculated from scheduled first departures and are not measures of reliability.',
            ]
          : [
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

    const meta = await store.meta;
    if (meta.dataType !== 'observed') {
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
        coverage: {
          observedEvents: 0,
          comparableScheduledEvents: 0,
          percent: null,
        },
        byDirection: {
          down: { sampleCount: 0, meanDelay: null, medianDelay: null, p90Delay: null },
          up: { sampleCount: 0, meanDelay: null, medianDelay: null, p90Delay: null },
        },
        byStation: [],
        byHour: [],
        reason:
          'No validated actual-running observations are configured. Delay statistics are withheld rather than estimated from scheduled times.',
      });
      return;
    }

    const stats = observedDelayStats({ routeId, from, to });
    const { rawValues: _rawValues, ...publicStats } = stats;
    response.json({
      routeId,
      dataType: 'observed',
      available: publicStats.sampleCount > 0,
      sampleCount: publicStats.sampleCount,
      observedEventCount: publicStats.sampleCount,
      unit: 'minutes',
      period: { from: from || null, to: to || null },
      metrics: {
        meanDelay: publicStats.meanDelay,
        medianDelay: publicStats.medianDelay,
        p90Delay: publicStats.p90Delay,
      },
      coverage: {
        observedEvents: publicStats.sampleCount,
        comparableScheduledEvents: publicStats.comparableScheduledEvents,
        percent: publicStats.coveragePercent,
      },
      byDirection: publicStats.byDirection,
      byStation: publicStats.byStation,
      byHour: publicStats.byHour,
      coverageNote:
        'Only stops with a third-party reported observation are included. Missing observations are not treated as on-time.',
      limitations: [
        'Third-party historical data, not an official railway record or a live feed.',
        'Coverage is partial and uneven; station-level figures with few samples are weak.',
        'The source reports 0 for both on-time and early arrivals; delay is floored at zero.',
      ],
    });
  });

  router.get('/analytics/scenarios', async (request, response) => {
    const meta = await store.meta;
    const routeId = request.query.routeId || null;
    const unavailable = (reason) => {
      response.json({
        available: false,
        dataType: 'synthetic_scenario',
        isSynthetic: meta.isSynthetic === true,
        isSimulation: meta.isSynthetic === true,
        routeId,
        reason,
      });
    };

    if (meta.isSynthetic !== true || meta.dataType !== 'synthetic_scheduled') {
      unavailable(
        'Corridor scenarios are generated only for the labelled synthetic release; this release has no scenario data.',
      );
      return;
    }

    if (routeId && !(await store.getRoute(routeId))) {
      throw new ApiError(404, 'UNKNOWN_ROUTE', `Route '${routeId}' is not in the current data release.`);
    }

    let report;
    try {
      report = JSON.parse(fs.readFileSync(appConfig.scenarioReportPath, 'utf8'));
    } catch {
      unavailable(
        "The scenario report is not available. Run 'python -m pipeline.scenarios' to generate it.",
      );
      return;
    }

    if (report?.releaseId !== meta.releaseId) {
      unavailable('The scenario report belongs to a different data release.');
      return;
    }
    if (routeId && report?.routeId && report.routeId !== routeId) {
      unavailable('The scenario report does not cover the selected route.');
      return;
    }
    if (report?.isSynthetic !== true || report?.isSimulation !== true) {
      unavailable('The scenario report is not labelled as a simulation and will not be served.');
      return;
    }

    response.json({
      ...report,
      available: true,
      routeId: routeId || report.routeId,
      releaseDataType: meta.dataType,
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

    const targetEvent = service.events.find((event) => event.stationId === targetStationId);
    if (!targetEvent) {
      throw new ApiError(
        422,
        'STATION_NOT_ON_SERVICE',
        `Station '${targetStationId}' is not part of service '${serviceId}'.`,
      );
    }
    if (!targetEvent.scheduledArrival) {
      throw new ApiError(
        422,
        'ORIGIN_NOT_PREDICTABLE',
        'The origin station has no scheduled arrival and is not a prediction target.',
        { expose: true },
      );
    }

    const meta = await store.meta;
    const isObservedRelease = meta.dataType === 'observed';
    const isSimulationRelease = meta.isSynthetic === true;

    if (isObservedRelease) {
      if (meta.predictionAvailable !== true || meta.predictionMode !== 'observed_historical') {
        throw new ApiError(
          503,
          'PREDICTION_UNAVAILABLE',
          meta.predictionUnavailableReason ||
            'Observed delay prediction requires an evaluated observed model for this release.',
          { expose: true },
        );
      }
    } else if (!isSimulationRelease) {
      // Real scheduled releases never use a model. Simulation predictions are
      // permitted only for the labelled synthetic release.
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
        isObservedRelease
          ? 'The observed model service is unreachable. No estimate was produced.'
          : 'The simulation model service is unreachable. No estimate was produced.',
        { expose: true, details: { reason: error.message } },
      );
    }

    if (!result.ok) {
      const code = result.body?.error?.code || 'PREDICTION_UNAVAILABLE';
      const message =
        result.body?.error?.message ||
        result.body?.reason ||
        (isObservedRelease
          ? 'The observed model did not produce an estimate.'
          : 'The simulation model did not produce an estimate.');
      throw new ApiError(
        result.status >= 400 && result.status < 600 ? result.status : 503,
        code,
        message,
        { expose: true },
      );
    }

    if (isObservedRelease) {
      if (
        result.body?.predictionStatus !== 'observed_historical' ||
        result.body?.mode !== 'observed_historical' ||
        result.body?.isSimulation !== false ||
        result.body?.isSynthetic !== false
      ) {
        throw new ApiError(
          503,
          'PREDICTION_UNAVAILABLE',
          'The model service did not return a labelled observed-historical response.',
          { expose: true },
        );
      }
      if (result.body?.releaseId !== meta.releaseId) {
        throw new ApiError(
          503,
          'MODEL_RELEASE_MISMATCH',
          'The observed model was evaluated on a different holdout release.',
          { expose: true },
        );
      }
      response.json({
        ...result.body,
        releaseId: meta.releaseId,
        dataType: meta.dataType,
        isSynthetic: false,
        isSimulation: false,
      });
      return;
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
