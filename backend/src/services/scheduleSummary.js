function roundOne(value) {
  return Math.round(value * 10) / 10;
}

function median(values) {
  if (values.length === 0) return null;
  const sorted = [...values].sort((left, right) => left - right);
  const middle = Math.floor(sorted.length / 2);
  if (sorted.length % 2 === 1) return sorted[middle];
  return (sorted[middle - 1] + sorted[middle]) / 2;
}

function headwayStats(services) {
  const departures = services
    .map((service) => Date.parse(service.firstDeparture))
    .filter((value) => Number.isFinite(value))
    .sort((left, right) => left - right);

  if (departures.length < 2) return null;

  const gaps = [];
  for (let index = 1; index < departures.length; index += 1) {
    const gapMinutes = (departures[index] - departures[index - 1]) / 60_000;
    if (gapMinutes > 0) gaps.push(gapMinutes);
  }
  if (gaps.length === 0) return null;

  return {
    sampleCount: gaps.length,
    minMinutes: roundOne(Math.min(...gaps)),
    medianMinutes: roundOne(median(gaps)),
    meanMinutes: roundOne(gaps.reduce((total, gap) => total + gap, 0) / gaps.length),
    maxMinutes: roundOne(Math.max(...gaps)),
  };
}

// Release timestamps are normalised to +05:30 by the Python pipeline, so the
// hour component is already the Asia/Kolkata hour.
function hourOf(isoTimestamp) {
  return isoTimestamp.slice(11, 13);
}

export function summariseSchedule(services) {
  const departures = services
    .map((service) => service.firstDeparture)
    .filter(Boolean)
    .sort((left, right) => left.localeCompare(right));
  const arrivals = services
    .map((service) => service.lastArrival)
    .filter(Boolean)
    .sort((left, right) => left.localeCompare(right));

  const departuresByHour = {};
  for (const service of services) {
    if (!service.firstDeparture) continue;
    const hour = hourOf(service.firstDeparture);
    departuresByHour[hour] = (departuresByHour[hour] || 0) + 1;
  }

  const byDirection = {};
  for (const direction of ['up', 'down']) {
    const matching = services.filter((service) => service.direction === direction);
    if (matching.length === 0) continue;
    byDirection[direction] = {
      serviceCount: matching.length,
      headwayMinutes: headwayStats(matching),
      journeyMinutes: journeyStats(matching),
    };
  }

  return {
    sampleCount: services.length,
    firstDeparture: departures[0] || null,
    lastArrival: arrivals[arrivals.length - 1] || null,
    headwayMinutes: headwayStats(services),
    journeyMinutes: journeyStats(services),
    departuresByHour: Object.fromEntries(
      Object.entries(departuresByHour).sort(([left], [right]) => left.localeCompare(right)),
    ),
    byDirection,
  };
}

function journeyStats(services) {
  const journeys = services
    .map((service) => service.durationMinutes)
    .filter((value) => Number.isFinite(value));
  if (journeys.length === 0) return null;
  return {
    sampleCount: journeys.length,
    minMinutes: Math.min(...journeys),
    medianMinutes: roundOne(median(journeys)),
    meanMinutes: roundOne(journeys.reduce((total, value) => total + value, 0) / journeys.length),
    maxMinutes: Math.max(...journeys),
  };
}
