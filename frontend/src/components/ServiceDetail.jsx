import { directionLabel, formatMinutes, formatTime } from '../format.js';
import { EmptyState, ErrorState, LoadingBlock, StatusBadge } from './ui.jsx';

export function ServiceDetail({ serviceId, detail, onClose }) {
  if (!serviceId) {
    return (
      <aside className="detail-card detail-card--empty" aria-label="Service detail">
        <EmptyState title="Select a service">Choose a service row to inspect its scheduled station events.</EmptyState>
      </aside>
    );
  }

  return (
    <aside className="detail-card" aria-label="Service detail">
      <div className="detail-card__header">
        <div>
          <p className="eyebrow">
            {detail.data?.dataType === 'observed' ? 'Observed historical service' : 'Scheduled service'}
          </p>
          <h3>{serviceId}</h3>
        </div>
        <button type="button" className="button button--ghost" onClick={onClose} aria-label="Close service detail">
          Close
        </button>
      </div>

      {detail.loading ? <LoadingBlock label="Loading service events" rows={4} /> : null}
      {detail.error ? <ErrorState error={detail.error} compact onRetry={detail.reload} /> : null}

      {detail.data ? (
        <>
          <p className="detail-card__meta">
            <StatusBadge tone={detail.data.dataType === 'observed' ? 'observed' : 'scheduled'}>
              {detail.data.dataType}
            </StatusBadge>{' '}
            {directionLabel(detail.data.direction, detail.data.towards)} · {detail.data.serviceDate}
          </p>
          <p className="detail-card__notice">{detail.data.notice}</p>

          <ol className="timeline">
            {detail.data.events.map((event) => (
              <li key={`${event.stationId}-${event.stationSequence}`} className="timeline__item">
                <span className="timeline__sequence">{event.stationSequence}</span>
                <div className="timeline__station">
                  <strong>{event.stationName}</strong>
                  <span>{event.stationId}</span>
                </div>
                <dl className="timeline__times">
                  <div>
                    <dt>Arr</dt>
                    <dd>
                      <time dateTime={event.scheduledArrival || undefined}>
                        {event.scheduledArrival ? formatTime(event.scheduledArrival) : 'Origin'}
                      </time>
                    </dd>
                  </div>
                  <div>
                    <dt>Dep</dt>
                    <dd>
                      <time dateTime={event.scheduledDeparture || undefined}>
                        {event.scheduledDeparture ? formatTime(event.scheduledDeparture) : 'Terminus'}
                      </time>
                    </dd>
                  </div>
                  {event.observedDelayMinutes !== null && event.observedDelayMinutes !== undefined ? (
                    <div>
                      <dt>Obs</dt>
                      <dd>
                        {event.observedArrival ? formatTime(event.observedArrival) : '—'}
                        {' · '}
                        {formatMinutes(event.observedDelayMinutes)}
                      </dd>
                    </div>
                  ) : null}
                </dl>
              </li>
            ))}
          </ol>

          <p className="detail-card__footnote">
            {detail.data.events.length} scheduled events · observed events: {detail.data.observedEventCount} ·
            journey {formatMinutes(
              detail.data.events.length > 1
                ? (new Date(detail.data.events.at(-1).scheduledArrival) -
                    new Date(detail.data.events[0].scheduledDeparture)) /
                    60000
                : null,
            )}
          </p>
        </>
      ) : null}
    </aside>
  );
}
