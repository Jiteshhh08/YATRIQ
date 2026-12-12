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
      <StatusBadge tone={data.ready?.ready ? 'observed' : 'muted'}>
        OBSERVED PREDICTION {data.observed?.available ? 'AVAILABLE' : 'DISABLED'}
      </StatusBadge>{' '}
      <StatusBadge tone={data.simulation?.available ? 'synthetic' : 'muted'}>
        SIMULATION {data.simulation?.available ? 'AVAILABLE' : 'UNAVAILABLE'}
      </StatusBadge>
    </p>
  );
}

function UnavailablePanel({ meta, mlHealth, reasons, mode }) {
  const observedReason = mlHealth.data?.observed?.reason;
  return (
    <>
      <div className="notice notice--warning">
        <h3>{mode === 'observed_historical' ? 'No observed estimate is shown' : 'No real prediction is shown'}</h3>
        <p>
          {meta?.predictionUnavailableReason ||
            observedReason ||
            'No validated model is available. A delay estimate is withheld rather than derived from scheduled times.'}
        </p>
      </div>

      <dl className="metric-grid">
        <div className="metric">
          <dt>Observed events</dt>
          <dd>{formatCount(meta?.observedEventCount ?? 0)}</dd>
        </div>
        <div className="metric">
          <dt>Observed prediction</dt>
          <dd>{mlHealth.data?.observed?.available ? 'Available' : 'Disabled'}</dd>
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
        The API returns HTTP 503 for prediction requests until an evaluated model exists for the
        active release. Scheduled times are never substituted for observed labels.
      </p>
    </>
  );
}

export function PredictionPanel({ meta, mlHealth, routeId, direction, serviceDate }) {
  const observed = mlHealth.data?.observed;
  const simulation = mlHealth.data?.simulation;
  const isObservedRelease = meta?.dataType === 'observed';
  const isSimulationRelease = !isObservedRelease && meta?.isSynthetic === true;
  const mode = isObservedRelease
    ? 'observed_historical'
    : isSimulationRelease
      ? 'simulation'
      : 'scheduled';
  const observedMode = mode === 'observed_historical';
  const active = observedMode ? observed : isSimulationRelease ? simulation : null;
  const modeAvailable = Boolean(active?.available);
  const filters = { routeId, direction, serviceDate };

  const firstPage = useApi(
    routeId
      ? `/api/v1/services${queryString({ ...filters, limit: PAGE_SIZE, offset: 0 })}`
      : null,
    { enabled: modeAvailable },
  );
  const secondPage = useApi(
    routeId && firstPage.data?.pagination?.hasMore
      ? `/api/v1/services${queryString({ ...filters, limit: PAGE_SIZE, offset: PAGE_SIZE })}`
      : null,
    { enabled: modeAvailable },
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
    { enabled: modeAvailable && Boolean(selectedServiceId) },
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

  const metrics = active?.model?.metrics;
  const baselines = active?.model?.baselines;
  const reasons = mlHealth.data?.ready?.reasons || [];

  return (
    <div className="stack stack--loose">
      <section className="panel" aria-labelledby="prediction-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Decision support</p>
            <h2 id="prediction-heading">Delay prediction</h2>
          </div>
          <StatusBadge tone={!modeAvailable ? 'muted' : observedMode ? 'observed' : 'synthetic'}>
            {!modeAvailable ? 'UNAVAILABLE' : observedMode ? 'OBSERVED HISTORICAL' : 'SIMULATION'}
          </StatusBadge>
        </div>

        {mlHealth.loading && !mlHealth.data ? (
          <LoadingBlock label="Checking model availability" rows={3} />
        ) : mlHealth.error ? (
          <ErrorState error={mlHealth.error} onRetry={mlHealth.reload} compact />
        ) : modeAvailable ? (
          <>
            <div className="notice notice--warning">
              <h3>
                {observedMode
                  ? 'Retrospective historical estimate — not live'
                  : 'Simulation only — not real Mumbai performance'}
              </h3>
              <p>{observedMode ? observed.notice : simulation.notice}</p>
              <p>
                {observedMode
                  ? 'The model was trained on third-party observed Mumbai EMU runs and evaluated on a later closed holdout. It must not be used for live travel decisions, operations, safety, or passenger information.'
                  : 'The model was trained on generated delay labels for this synthetic corridor. It must not be used for travel decisions, operations, safety, or passenger information.'}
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
                {submitting
                  ? observedMode
                    ? 'Estimating…'
                    : 'Running simulation…'
                  : observedMode
                    ? 'Estimate historical delay'
                    : 'Run simulation'}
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
                <h3>{observedMode ? 'Estimate did not run' : 'Simulation did not run'}</h3>
                <p>{submitError.message}</p>
              </div>
            ) : null}

            {result ? (
              <div className="prediction-result" aria-live="polite">
                <div>
                  <p className="eyebrow">
                    {result.isSimulation ? 'Simulated estimate' : 'Historical holdout estimate'}
                  </p>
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
                  {result.isSimulation
                    ? 'Error figures come from simulated held-out rows. They are not real-world accuracy and do not describe a confidence interval.'
                    : 'Error figures come from a chronological holdout of third-party observed labels. They are retrospective, not live accuracy, and do not describe a confidence interval.'}
                </p>
              </div>
            ) : null}

            <dl className="metric-grid">
              <div className="metric">
                <dt>{observedMode ? 'Observed holdout MAE' : 'Simulation holdout MAE'}</dt>
                <dd>{formatMinutes(metrics?.maeMinutes)}</dd>
              </div>
              <div className="metric">
                <dt>Zero-delay baseline</dt>
                <dd>{formatMinutes(baselines?.zeroDelay ?? baselines?.zeroDelayMaeMinutes)}</dd>
              </div>
              <div className="metric">
                <dt>Station/peak baseline</dt>
                <dd>
                  {formatMinutes(
                    baselines?.stationPeakMedian ?? baselines?.stationPeakMedianMaeMinutes,
                  )}
                </dd>
              </div>
              <div className="metric">
                <dt>Model</dt>
                <dd>
                  {active.model?.name} {active.model?.version}
                </dd>
              </div>
            </dl>

            <p className="panel__footnote">
              {observedMode
                ? 'The model uses scheduled timetable features plus the train’s historical median delay. Its margin over the station/peak baseline is small; it does not use live positions, signalling, weather, or incident data.'
                : 'The model uses scheduled timetable features only. Its margin over the station/peak baseline is small; it does not use live positions, signalling, or weather. \'Zero delay\' is the scheduled time.'}
            </p>
          </>
        ) : (
          <UnavailablePanel meta={meta} mlHealth={mlHealth} reasons={reasons} mode={mode} />
        )}

        <ServiceStatus mlHealth={mlHealth} />
      </section>

      {modeAvailable && Array.isArray(active?.limitations) && active.limitations.length > 0 ? (
        <section className="panel" aria-labelledby="simulation-limits-heading">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Honest limits</p>
              <h2 id="simulation-limits-heading">
                {observedMode ? 'What this historical model does not show' : 'What this simulation does not show'}
              </h2>
            </div>
          </div>
          <ul className="reason-list">
            {active.limitations.map((limitation) => (
              <li key={limitation}>{limitation}</li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
