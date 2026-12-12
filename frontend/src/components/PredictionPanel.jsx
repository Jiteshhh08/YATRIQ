import { useEffect, useMemo, useState } from 'react';

import { postJson } from '../api.js';
import { formatCount, formatMinutes, formatTime } from '../format.js';
import { useApi } from '../hooks/useApi.js';
import { ErrorState, LoadingBlock, StatusBadge } from './ui.jsx';

const PAGE_SIZE = 200;

function queryString(params) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, value);
    }
  }
  const serialised = search.toString();
  return serialised ? `?${serialised}` : '';
}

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

  return (
    <p>
      <StatusBadge tone="muted">ML SERVICE REACHABLE</StatusBadge>{' '}
      <StatusBadge tone="muted">
        REAL PREDICTION {data.ready?.ready ? 'READY' : 'DISABLED'}
      </StatusBadge>{' '}
      <StatusBadge tone={data.simulation?.available ? 'synthetic' : 'muted'}>
        SIMULATION {data.simulation?.available ? 'AVAILABLE' : 'UNAVAILABLE'}
      </StatusBadge>
    </p>
  );
}

function UnavailablePanel({ meta, mlHealth, reasons }) {
  return (
    <>
      <div className="notice notice--warning">
        <h3>No real prediction is shown</h3>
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
          <dt>Real prediction available</dt>
          <dd>{meta?.predictionAvailable ? 'Yes' : 'No'}</dd>
        </div>
        <div className="metric">
          <dt>Simulation model</dt>
          <dd>{mlHealth.data?.simulation?.available ? 'Available' : 'Unavailable'}</dd>
        </div>
      </dl>

      {reasons.length > 0 ? (
        <ul className="reason-list">
          {reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      ) : null}

      <p className="panel__footnote">
        The API returns HTTP 503 for every real prediction request until actual running
        observations provide training labels and an evaluated real model artefact is registered.
      </p>
    </>
  );
}

export function PredictionPanel({ meta, mlHealth, routeId, direction, serviceDate }) {
  const simulation = mlHealth.data?.simulation;
  const simulationAvailable = Boolean(simulation?.available);
  const filters = { routeId, direction, serviceDate };

  const firstPage = useApi(
    routeId
      ? `/api/v1/services${queryString({ ...filters, limit: PAGE_SIZE, offset: 0 })}`
      : null,
    { enabled: simulationAvailable },
  );
  const secondPage = useApi(
    routeId && firstPage.data?.pagination?.hasMore
      ? `/api/v1/services${queryString({ ...filters, limit: PAGE_SIZE, offset: PAGE_SIZE })}`
      : null,
    { enabled: simulationAvailable },
  );

  const serviceOptions = useMemo(() => {
    const byId = new Map();
    for (const service of [
      ...(firstPage.data?.services || []),
      ...(secondPage.data?.services || []),
    ]) {
      byId.set(service.serviceId, service);
    }
    return [...byId.values()].sort((left, right) =>
      String(left.firstDeparture).localeCompare(String(right.firstDeparture)),
    );
  }, [firstPage.data, secondPage.data]);

  const [selectedServiceId, setSelectedServiceId] = useState('');
  const [targetStationId, setTargetStationId] = useState('');
  const [result, setResult] = useState(null);
  const [submitError, setSubmitError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (selectedServiceId && serviceOptions.some((service) => service.serviceId === selectedServiceId)) {
      return;
    }
    setSelectedServiceId(serviceOptions[0]?.serviceId || '');
  }, [serviceOptions, selectedServiceId]);

  const events = useApi(
    selectedServiceId
      ? `/api/v1/services/${encodeURIComponent(selectedServiceId)}/events`
      : null,
    { enabled: simulationAvailable && Boolean(selectedServiceId) },
  );

  const stationOptions = useMemo(
    () => (events.data?.events || []).filter((event) => event.scheduledArrival),
    [events.data],
  );

  useEffect(() => {
    if (targetStationId && stationOptions.some((event) => event.stationId === targetStationId)) {
      return;
    }
    const preferred =
      stationOptions.find((event) => event.stationName === 'Dadar') ||
      stationOptions[Math.floor(stationOptions.length / 2)] ||
      stationOptions[0];
    setTargetStationId(preferred?.stationId || '');
  }, [stationOptions, targetStationId]);

  useEffect(() => {
    setResult(null);
    setSubmitError(null);
  }, [selectedServiceId, targetStationId]);

  async function handleSubmit(event) {
    event.preventDefault();
    if (!selectedServiceId || !targetStationId) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const response = await postJson('/api/v1/predictions/delay', {
        serviceId: selectedServiceId,
        serviceDate,
        targetStationId,
      });
      setResult(response);
    } catch (error) {
      setSubmitError(error);
      setResult(null);
    } finally {
      setSubmitting(false);
    }
  }

  const metrics = simulation?.metrics;
  const baselines = simulation?.baselines;
  const reasons = mlHealth.data?.ready?.reasons || [];

  return (
    <div className="stack stack--loose">
      <section className="panel" aria-labelledby="prediction-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Decision support</p>
            <h2 id="prediction-heading">Delay prediction</h2>
          </div>
          <StatusBadge tone={simulationAvailable ? 'synthetic' : 'muted'}>
            {simulationAvailable ? 'SIMULATION' : 'UNAVAILABLE'}
          </StatusBadge>
        </div>

        {mlHealth.loading && !mlHealth.data ? (
          <LoadingBlock label="Checking model availability" rows={3} />
        ) : mlHealth.error ? (
          <ErrorState error={mlHealth.error} onRetry={mlHealth.reload} compact />
        ) : simulationAvailable ? (
          <>
            <div className="notice notice--warning">
              <h3>Simulation only — not real Mumbai performance</h3>
              <p>{simulation.notice}</p>
              <p>
                The model was trained on generated delay labels for this synthetic corridor. It
                must not be used for travel decisions, operations, safety, or passenger information.
              </p>
            </div>

            <form className="prediction-form" onSubmit={handleSubmit}>
              <label className="field">
                <span>Service</span>
                <select
                  value={selectedServiceId}
                  onChange={(event) => setSelectedServiceId(event.target.value)}
                  disabled={firstPage.loading || serviceOptions.length === 0 || submitting}
                >
                  {serviceOptions.map((service) => (
                    <option key={service.serviceId} value={service.serviceId}>
                      {formatTime(service.firstDeparture)} · {service.serviceId} ·{' '}
                      {service.direction === 'down' ? 'Down' : 'Up'}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field">
                <span>Target station</span>
                <select
                  value={targetStationId}
                  onChange={(event) => setTargetStationId(event.target.value)}
                  disabled={events.loading || stationOptions.length === 0 || submitting}
                >
                  {stationOptions.map((event) => (
                    <option key={event.stationId} value={event.stationId}>
                      {event.stationName} · scheduled {formatTime(event.scheduledArrival)}
                    </option>
                  ))}
                </select>
              </label>

              <button
                type="submit"
                className="button"
                disabled={
                  submitting ||
                  !selectedServiceId ||
                  !targetStationId ||
                  events.loading ||
                  stationOptions.length === 0
                }
              >
                {submitting ? 'Running simulation…' : 'Run simulation'}
              </button>
            </form>

            {firstPage.error ? (
              <ErrorState error={firstPage.error} onRetry={firstPage.reload} compact />
            ) : null}
            {events.error ? (
              <ErrorState error={events.error} onRetry={events.reload} compact />
            ) : null}

            {submitError ? (
              <div className="notice notice--warning" role="alert">
                <h3>Simulation did not run</h3>
                <p>{submitError.message}</p>
              </div>
            ) : null}

            {result ? (
              <div className="prediction-result" aria-live="polite">
                <div>
                  <p className="eyebrow">Simulated estimate</p>
                  <p className="prediction-result__value">
                    {formatMinutes(result.prediction.delayMinutes)}
                  </p>
                  <p className="muted">
                    {result.target.stationName} · expected arrival{' '}
                    {formatTime(result.prediction.predictedArrival)} vs scheduled{' '}
                    {formatTime(result.target.scheduledArrival)}
                  </p>
                </div>
                <dl className="metric-grid">
                  <div className="metric">
                    <dt>Holdout MAE</dt>
                    <dd>{formatMinutes(result.model.metrics.maeMinutes)}</dd>
                  </div>
                  <div className="metric">
                    <dt>Holdout RMSE</dt>
                    <dd>{formatMinutes(result.model.metrics.rmseMinutes)}</dd>
                  </div>
                  <div className="metric">
                    <dt>Holdout rows</dt>
                    <dd>{formatCount(result.model.metrics.sampleCount)}</dd>
                  </div>
                </dl>
                <p className="prediction-result__footnote">
                  Error figures come from simulated held-out rows. They are not real-world
                  accuracy and do not describe a confidence interval.
                </p>
              </div>
            ) : null}

            <dl className="metric-grid">
              <div className="metric">
                <dt>Simulation holdout MAE</dt>
                <dd>{formatMinutes(metrics?.maeMinutes)}</dd>
              </div>
              <div className="metric">
                <dt>Zero-delay baseline</dt>
                <dd>{formatMinutes(baselines?.zeroDelayMaeMinutes)}</dd>
              </div>
              <div className="metric">
                <dt>Station/peak baseline</dt>
                <dd>{formatMinutes(baselines?.stationPeakMedianMaeMinutes)}</dd>
              </div>
              <div className="metric">
                <dt>Model</dt>
                <dd>
                  {simulation.model?.name} {simulation.model?.version}
                </dd>
              </div>
            </dl>

            <p className="panel__footnote">
              The model uses scheduled timetable features only. Its margin over the
              station/peak baseline is small; it does not use live positions, signalling, or
              weather. 'Zero delay' is the scheduled time.
            </p>
          </>
        ) : (
          <UnavailablePanel meta={meta} mlHealth={mlHealth} reasons={reasons} />
        )}

        <ServiceStatus mlHealth={mlHealth} />
      </section>

      {simulationAvailable && Array.isArray(simulation?.limitations) && simulation.limitations.length > 0 ? (
        <section className="panel" aria-labelledby="simulation-limits-heading">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Honest limits</p>
              <h2 id="simulation-limits-heading">What this simulation does not show</h2>
            </div>
          </div>
          <ul className="reason-list">
            {simulation.limitations.map((limitation) => (
              <li key={limitation}>{limitation}</li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
