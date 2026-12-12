import { ErrorState, LoadingBlock, StatusBadge } from './ui.jsx';

function Metric({ label, value }) {
  return (
    <div className="metric">
      <dt>{label}</dt>
      <dd>{value === null || value === undefined ? 'Not available' : value}</dd>
    </div>
  );
}

export function DelayPanel({ delays }) {
  if (delays.loading) return <LoadingBlock label="Loading delay analytics" rows={2} />;
  if (delays.error) return <ErrorState error={delays.error} compact onRetry={delays.reload} />;
  if (!delays.data) return null;

  const { data } = delays;

  return (
    <section className="panel" aria-labelledby="delay-heading">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Observed performance</p>
          <h2 id="delay-heading">Delay analytics</h2>
        </div>
        <StatusBadge tone={data.available ? 'observed' : 'muted'}>
          {data.available ? 'OBSERVED' : 'NOT AVAILABLE'}
        </StatusBadge>
      </div>

      <div className="notice notice--warning">
        <h3>No validated observed data</h3>
        <p>{data.reason}</p>
        <p>
          Delay statistics are not estimated from scheduled times. Sample count is{' '}
          <strong>{data.sampleCount}</strong> and observed events are <strong>{data.observedEventCount}</strong>.
        </p>
      </div>

      <dl className="metric-grid">
        <Metric label="Mean delay" value={data.metrics.meanDelay} />
        <Metric label="Median delay" value={data.metrics.medianDelay} />
        <Metric label="90th percentile delay" value={data.metrics.p90Delay} />
        <Metric label="Sample count" value={data.sampleCount} />
      </dl>

      <p className="panel__footnote">
        Unit: {data.unit}. These values will only populate after an approved source with actual running
        observations is imported and validated.
      </p>
    </section>
  );
}
