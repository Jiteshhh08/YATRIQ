import { ErrorState, LoadingBlock, StatusBadge } from './ui.jsx';

function ServiceStatus({ mlHealth }) {
  if (mlHealth.loading) {
    return <p className="muted">Checking the ML service…</p>;
  }
  if (mlHealth.error) {
    return <p className="muted">ML service status could not be checked: {mlHealth.error.message}</p>;
  }

  const { data } = mlHealth;
  if (!data) return null;

  if (!data.reachable) {
    return (
      <p className="muted">
        ML service is not running. Start it with <code>uvicorn app.main:app</code> in
        <code> ml-service</code>.
      </p>
    );
  }

  const reasons = data.ready?.reasons || [];

  return (
    <div className="stack">
      <p>
        <StatusBadge tone="muted">ML SERVICE REACHABLE</StatusBadge>{' '}
        <StatusBadge tone="muted">MODEL {data.ready?.ready ? 'READY' : 'NOT TRAINED'}</StatusBadge>
      </p>
      {reasons.length > 0 ? (
        <ul className="reason-list">
          {reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function PredictionPanel({ meta, mlHealth }) {
  return (
    <section className="panel" aria-labelledby="prediction-heading">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Decision support</p>
          <h2 id="prediction-heading">Delay prediction</h2>
        </div>
        <StatusBadge tone="muted">UNAVAILABLE</StatusBadge>
      </div>

      <div className="notice notice--warning">
        <h3>No prediction is shown</h3>
        <p>
          {meta?.predictionUnavailableReason ||
            'No validated model is available. A delay estimate is withheld rather than derived from scheduled times.'}
        </p>
      </div>

      <dl className="metric-grid">
        <div className="metric">
          <dt>Observed events</dt>
          <dd>{meta?.observedEventCount ?? 0}</dd>
        </div>
        <div className="metric">
          <dt>Prediction available</dt>
          <dd>{meta?.predictionAvailable ? 'Yes' : 'No'}</dd>
        </div>
        <div className="metric">
          <dt>Model</dt>
          <dd>None registered</dd>
        </div>
      </dl>

      <ServiceStatus mlHealth={mlHealth} />

      <p className="panel__footnote">
        The API returns HTTP 503 for every prediction request until actual running observations
        provide training labels and an evaluated model artefact is registered.
      </p>
    </section>
  );
}
