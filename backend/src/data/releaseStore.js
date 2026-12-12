import fs from 'node:fs';

import { ApiError } from '../errors.js';

const REQUIRED_ARRAY_FIELDS = ['routes', 'stations', 'routeStations', 'services'];
const REQUIRED_FIELDS = ['schemaVersion', 'releaseId', 'dataType', 'predictionAvailable', 'quality', 'source'];

function assertReleaseShape(release) {
  if (!release || typeof release !== 'object') {
    throw new Error('Data release is not a JSON object.');
  }
  for (const field of REQUIRED_FIELDS) {
    if (!(field in release)) {
      throw new Error(`Data release is missing required field '${field}'.`);
    }
  }
  for (const field of REQUIRED_ARRAY_FIELDS) {
    if (!Array.isArray(release[field])) {
      throw new Error(`Data release field '${field}' must be an array.`);
    }
  }
  if (typeof release.predictionAvailable !== 'boolean') {
    throw new Error("Data release field 'predictionAvailable' must be a boolean.");
  }
  if (!Array.isArray(release.limitations)) {
    throw new Error("Data release field 'limitations' must be an array.");
  }
  for (const service of release.services) {
    if (!service.serviceId || !Array.isArray(service.events) || service.events.length === 0) {
      throw new Error('Every service must have a serviceId and at least one scheduled event.');
    }
  }
}

export class ReleaseStore {
  constructor(release) {
    assertReleaseShape(release);
    this.release = release;
    this.routeById = new Map(release.routes.map((route) => [route.routeId, route]));
    this.stationById = new Map(release.stations.map((station) => [station.stationId, station]));
    this.serviceById = new Map(release.services.map((service) => [service.serviceId, service]));
    this.services = [...release.services].sort(
      (left, right) =>
        String(left.firstDeparture || '').localeCompare(String(right.firstDeparture || '')) ||
        left.serviceId.localeCompare(right.serviceId),
    );
  }

  get meta() {
    const { release } = this;
    return {
      releaseId: release.releaseId,
      schemaVersion: release.schemaVersion,
      generatedAt: release.generatedAt,
      dataType: release.dataType,
      dataTypeLabel: release.dataTypeLabel,
      isSynthetic: release.isSynthetic,
      timetableVersion: release.timetableVersion,
      serviceDates: release.serviceDates,
      source: release.source,
      predictionAvailable: release.predictionAvailable,
      predictionUnavailableReason: release.predictionUnavailableReason,
      predictionMode: release.predictionMode,
      predictionNotice: release.predictionNotice,
      predictionModel: release.predictionModel,
      observedEventCount: release.observedEventCount,
      limitations: release.limitations,
      counts: release.quality?.counts,
      qualityStatus: release.quality?.status,
      datasetChecksum: release.quality?.datasetChecksum,
    };
  }

  listRoutes() {
    return this.release.routes;
  }

  getRoute(routeId) {
    return this.routeById.get(routeId);
  }

  listStations(routeId, direction) {
    const route = this.getRoute(routeId);
    if (!route) {
      throw new ApiError(404, 'UNKNOWN_ROUTE', `Route '${routeId}' is not in the current data release.`);
    }
    const resolvedDirection = direction || route.directions[0]?.direction;
    const knownDirection = route.directions.some((item) => item.direction === resolvedDirection);
    if (!knownDirection) {
      throw new ApiError(
        400,
        'INVALID_DIRECTION',
        `Direction '${resolvedDirection}' is not available for route '${routeId}'.`,
        { details: { directions: route.directions.map((item) => item.direction) } },
      );
    }

    const stations = this.release.routeStations
      .filter((entry) => entry.routeId === routeId && entry.direction === resolvedDirection)
      .sort((left, right) => left.stationSequence - right.stationSequence)
      .map((entry) => ({
        stationId: entry.stationId,
        name: this.stationById.get(entry.stationId)?.name || entry.stationId,
        stationSequence: entry.stationSequence,
      }));

    return { route, direction: resolvedDirection, stations };
  }

  listServices({ routeId, direction, serviceDate, limit, offset }) {
    const filtered = this.services.filter((service) => {
      if (routeId && service.routeId !== routeId) return false;
      if (direction && service.direction !== direction) return false;
      if (serviceDate && service.serviceDate !== serviceDate) return false;
      return true;
    });

    return {
      total: filtered.length,
      items: filtered.slice(offset, offset + limit).map(toServiceSummary),
    };
  }

  getService(serviceId) {
    return this.serviceById.get(serviceId);
  }

  servicesFor({ routeId, direction, serviceDate }) {
    return this.services
      .filter((service) => {
        if (routeId && service.routeId !== routeId) return false;
        if (direction && service.direction !== direction) return false;
        if (serviceDate && service.serviceDate !== serviceDate) return false;
        return true;
      })
      .map(toServiceSummary);
  }
}

export function loadReleaseFromFile(filePath) {
  let contents;
  try {
    contents = fs.readFileSync(filePath, 'utf8');
  } catch (error) {
    throw new Error(
      `Unable to read data release at '${filePath}'. Run 'python -m pipeline.build_release' first. (${error.code || error.message})`,
    );
  }

  let release;
  try {
    release = JSON.parse(contents);
  } catch (error) {
    throw new Error(`Data release at '${filePath}' is not valid JSON: ${error.message}`);
  }

  return new ReleaseStore(release);
}

export function toServiceSummary(service) {
  const { events, ...summary } = service;
  return { ...summary, eventCount: events.length };
}
