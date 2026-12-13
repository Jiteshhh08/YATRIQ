import { formatCount, formatMinutes, formatPercent } from '../format.js';
import { DelayByHourChart } from './DelayByHourChart.jsx';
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

  if (!data.available) {
    return (
      <section className="panel" aria-labelledby="delay-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Observed performance</p>
            <h2 id="delay-heading">Delay analytics</h2>
          </div>
          <StatusBadge tone="muted">NOT AVAILABLE</StatusBadge>
        </div>

        <div className="notice notice--warning">
          <h3>No validated observed data</h3>
          <p>{data.reason}</p>
          <p>
            Delay statistics are not estimated from scheduled times. Sample count is{' '}
            <strong>{data.sampleCount}</strong> and observed events are{' '}
            <strong>{data.observedEventCount}</strong>.
          </p>
        </div>

        <dl className="metric-grid">
          <Metric label="Mean delay" value={data.metrics.meanDelay} />
          <Metric label="Median delay" value={data.metrics.medianDelay} />
          <Metric label="90th percentile delay" value={data.metrics.p90Delay} />
          <Metric label="Sample count" value={data.sampleCount} />
        </dl>

        <p className="panel__footnote">
          Unit: {data.unit}. These values only populate after an approved source with actual running
          observations is imported and validated.
        </p>
      </section>
    );
  }

  const stationRows = (data.byStation || []).filter((station) => station.sampleCount > 0);
  const coverage = data.coverage || {};
  const byDirection = data.byDirection || {};

  return (
    <section className="panel" aria-labelledby="delay-heading">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Third-party observed performance</p>
          <h2 id="delay-heading">Delay analytics</h2>
        </div>
        <StatusBadge tone="observed">OBSERVED</StatusBadge>
      </div>

      <div className="notice notice--warning">
        <h3>Historical third-party observations — not live or official</h3>
        <p>{data.coverageNote}</p>
        <p>
          Observed events: <strong>{formatCount(data.observedEventCount)}</strong>. Missing
          observations are absence of evidence, not on-time running.
        </p>
      </div>

      <dl className="metric-grid">
        <Metric label="Mean delay" value={formatMinutes(data.metrics.meanDelay)} />
        <Metric label="Median delay" value={formatMinutes(data.metrics.medianDelay)} />
        <Metric label="90th percentile delay" value={formatMinutes(data.metrics.p90Delay)} />
        <Metric label="Sample count" value={formatCount(data.sampleCount)} />
        <Metric label="Coverage" value={formatPercent(coverage.percent)} />
      </dl>

      <p className="panel__footnote">
        {formatCount(coverage.observedEvents)} of{' '}
        {formatCount(coverage.comparableScheduledEvents)} comparable scheduled arrivals carry an
        observed report. Unreported stops are not counted as on time.
      </p>

      <div className="split">
        <DelayByHourChart series={data.byHour} />

        <div className="panel">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Direction comparison</p>
              <h3>Median observed delay</h3>
            </div>
          </div>
          <dl className="metric-grid">
            <Metric label="Down median" value={formatMinutes(byDirection.down?.medianDelay)} />
            <Metric label="Up median" value={formatMinutes(byDirection.up?.medianDelay)} />
            <Metric label="Down samples" value={formatCount(byDirection.down?.sampleCount)} />
            <Metric label="Up samples" value={formatCount(byDirection.up?.sampleCount)} />
          </dl>
          <p className="panel__footnote">
            Down and up directions are compared on the same release and period. Unequal sample
            counts make the comparison approximate.
          </p>
        </div>
      </div>

      {stationRows.length > 0 ? (
        <div className="table-scroll">
          <table className="services-table">
            <caption>Station-level observed delay, largest samples first</caption>
            <thead>
              <tr>
                <th scope="col">Station</th>
                <th scope="col">Samples</th>
                <th scope="col">Median</th>
                <th scope="col">P90</th>
              </tr>
            </thead>
            <tbody>
              {stationRows.map((station) => (
                <tr key={station.stationId}>
                  <th scope="row">{station.stationName}</th>
                  <td>{formatCount(station.sampleCount)}</td>
                  <td>{formatMinutes(station.medianDelay)}</td>
                  <td>{formatMinutes(station.p90Delay)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <ul className="reason-list">
        {(data.limitations || []).map((limitation) => (
          <li key={limitation}>{limitation}</li>
        ))}
      </ul>

      <p className="panel__footnote">
        Unit: {data.unit}. Delays are floored at zero because the source reports 0 for both on-time
        and early arrivals.
      </p>
    </section>
  );
}
