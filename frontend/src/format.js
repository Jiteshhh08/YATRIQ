const timeFormatter = new Intl.DateTimeFormat('en-GB', {
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
  timeZone: 'Asia/Kolkata',
});

const dateOnlyFormatter = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  timeZone: 'Asia/Kolkata',
});

export function formatTime(isoTimestamp) {
  if (!isoTimestamp) return '—';
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) return '—';
  return timeFormatter.format(parsed);
}

export function formatShortDate(dateString) {
  if (!dateString) return '—';
  const parsed = new Date(`${dateString}T00:00:00+05:30`);
  if (Number.isNaN(parsed.getTime())) return '—';
  return dateOnlyFormatter.format(parsed);
}

export function formatMinutes(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
  const rounded = Math.round(Number(value) * 10) / 10;
  return `${rounded} min`;
}

export function formatCount(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
  return new Intl.NumberFormat('en-IN').format(Number(value));
}

export function formatPercent(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
  return `${Math.round(Number(value) * 100) / 100}%`;
}

export function directionLabel(direction, towards) {
  if (direction === 'down') return towards ? `Down · towards ${towards}` : 'Down';
  if (direction === 'up') return towards ? `Up · towards ${towards}` : 'Up';
  return direction || '—';
}

export function buildHourSeries(departuresByHour) {
  if (!departuresByHour) return [];
  return Object.entries(departuresByHour)
    .map(([hour, count]) => ({ hour: String(hour).padStart(2, '0'), count: Number(count) }))
    .filter((entry) => Number.isFinite(entry.count))
    .sort((left, right) => left.hour.localeCompare(right.hour));
}

export function shortChecksum(checksum, length = 12) {
  if (!checksum) return '—';
  return checksum.length > length ? `${checksum.slice(0, length)}…` : checksum;
}
