import { formatShortDate } from '../format.js';
import { StatusBadge } from './ui.jsx';

export function DataBanner({ meta }) {
  const synthetic = Boolean(meta?.isSynthetic);

  return (
    <section className="data-banner" aria-label="Dataset status">
      <div className="data-banner__badges">
        <StatusBadge tone={synthetic ? 'synthetic' : 'scheduled'}>
          {synthetic ? 'SYNTHETIC SCHEDULED DATA' : 'SCHEDULED DATA'}
        </StatusBadge>
        <StatusBadge tone="muted">NO OBSERVED EVENTS</StatusBadge>
        <StatusBadge tone="muted">
          {meta?.predictionAvailable ? 'PREDICTION ENABLED' : 'PREDICTION DISABLED'}
        </StatusBadge>
      </div>
      <p className="data-banner__title">
        {synthetic
          ? 'Demo corridor built from a generated timetable fixture.'
          : 'Scheduled timetable release.'}
      </p>
      <p className="data-banner__body">
        {synthetic
          ? 'Station names describe the Western Line, but every service and time is generated. This is not a railway timetable and must not be read as live or historical performance.'
          : 'Times are planned values. No actual running observations are configured, so delay and reliability claims are withheld.'}
      </p>
      <p className="data-banner__meta">
        Release <code>{meta?.releaseId || '—'}</code>
        {meta?.serviceDates?.length
          ? ` · Service date ${meta.serviceDates.map(formatShortDate).join(', ')}`
          : ''}
      </p>
    </section>
  );
}
