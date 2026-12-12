import { formatCount, formatShortDate } from '../format.js';
import { StatusBadge } from './ui.jsx';

export function DataBanner({ meta }) {
  const synthetic = Boolean(meta?.isSynthetic);
  const observed = meta?.dataType === 'observed';
  const observedCount = Number(meta?.observedEventCount || 0);

  return (
    <section className="data-banner" aria-label="Dataset status">
      <div className="data-banner__badges">
        <StatusBadge tone={observed ? 'observed' : synthetic ? 'synthetic' : 'scheduled'}>
          {observed
            ? 'THIRD-PARTY OBSERVED (HISTORICAL)'
            : synthetic
              ? 'SYNTHETIC SCHEDULED DATA'
              : 'SCHEDULED DATA'}
        </StatusBadge>
        <StatusBadge tone={observed ? 'observed' : 'muted'}>
          {observed ? `${formatCount(observedCount)} OBSERVED EVENTS` : 'NO OBSERVED EVENTS'}
        </StatusBadge>
        <StatusBadge tone={meta?.predictionAvailable ? 'observed' : 'muted'}>
          {meta?.predictionAvailable ? 'HISTORICAL PREDICTION ENABLED' : 'PREDICTION DISABLED'}
        </StatusBadge>
      </div>
      <p className="data-banner__title">
        {observed
          ? 'Third-party observed running data for a historical holdout.'
          : synthetic
            ? 'Demo corridor built from a generated timetable fixture.'
            : 'Scheduled timetable release.'}
      </p>
      <p className="data-banner__body">
        {observed
          ? 'Actual arrival times come from an independent third-party dataset, not from Indian Railways. They are historical records for a closed holdout window, not a live feed. Missing observations are not treated as on-time.'
          : synthetic
            ? 'Station names describe the Western Line, but every service and time is generated. This is not a railway timetable and must not be read as live or historical performance.'
            : 'Times are planned values. No actual running observations are configured, so delay and reliability claims are withheld.'}
      </p>
      <p className="data-banner__meta">
        Release <code>{meta?.releaseId || '—'}</code>
        {meta?.serviceDates?.length
          ? ` · Service date ${meta.serviceDates.map(formatShortDate).join(', ')}`
          : ''}
        {observed ? ' · Not official · Not live' : ''}
      </p>
    </section>
  );
}
