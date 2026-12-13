import { useEffect, useState } from 'react';

import { formatCount, formatMinutes } from '../format.js';
import { ErrorState, LoadingBlock, StatusBadge } from './ui.jsx';

function formatDelta(value, unit = 'min') {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
  const rounded = Math.round(Number(value) * 10) / 10;
  const sign = rounded > 0 ? '+' : '';
  return `${sign}${rounded} ${unit}`;
}

export function ScenarioPanel({ scenarios, meta, routeName }) {
  const [selectedId, setSelectedId] = useState('baseline');

  const available = scenarios.data?.available === true;
  const scenarioList = scenarios.data?.scenarios || [];

  useEffect(() => {
    if (!available) return;
    if (scenarioList.some((scenario) => scenario.scenarioId === selectedId)) return;
    setSelectedId(scenarioList[0]?.scenarioId || 'baseline');
  }, [available, scenarioList, selectedId]);

  if (scenarios.loading) {
    return <LoadingBlock label="Loading corridor scenarios" rows={3} />;
  }
  if (scenarios.error) {
    return <ErrorState error={scenarios.error} onRetry={scenarios.reload} />;
  }
  if (!scenarios.data) return null;

  if (!available) {
    return (
      <section className="panel" aria-labelledby="scenario-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Documented assumptions</p>
            <h2 id="scenario-heading">What-if corridor scenarios</h2>
          </div>
          <StatusBadge tone="muted">NOT AVAILABLE</StatusBadge>
        </div>
        <div className="notice notice--warning">
          <h3>No scenario report is shown</h3>
          <p>{scenarios.data.reason}</p>
          <p>
            Scenarios replay a synthetic timetable under documented assumptions. They are never
            attached to a real or observed release.
          </p>
        </div>
        <p className="panel__footnote">
          Run <code>python -m pipeline.scenarios</code> to regenerate the committed synthetic
          scenario report.
        </p>
      </section>
    );
  }

  const selected =
    scenarioList.find((scenario) => scenario.scenarioId === selectedId) || scenarioList[0];
  const deltas = new Map(
    (scenarios.data.comparison?.deltas || []).map((delta) => [delta.scenarioId, delta]),
  );
  const stationRows = (selected?.byStation || []).filter((station) => station.sampleCount > 0);

  return (
    <div className="stack stack--loose">
      <section className="panel" aria-labelledby="scenario-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Transparent corridor simulation</p>
            <h2 id="scenario-heading">What-if scenarios · {routeName || 'Corridor'}</h2>
          </div>
          <StatusBadge tone="synthetic">SIMULATION ONLY</StatusBadge>
        </div>

        <div className="notice notice--warning">
          <h3>Generated assumptions — not observations or a forecast</h3>
          <p>{scenarios.data.notice}</p>
          <p>
            Incident station:{' '}
            <strong>{scenarios.data.incidentStation?.stationName || '—'}</strong>. The comparison
            isolates the modelled incident; it does not estimate how often such incidents occur.
          </p>
        </div>

        <table className="services-table">
          <caption>
            Scenario summary. Deltas are measured against the no-incident baseline.
          </caption>
          <thead>
            <tr>
              <th scope="col">Scenario</th>
              <th scope="col">Mean</th>
              <th scope="col">Median</th>
              <th scope="col">P90</th>
              <th scope="col">Late arrivals</th>
              <th scope="col">Excess minutes</th>
              <th scope="col">Mean delta</th>
            </tr>
          </thead>
          <tbody>
            {scenarioList.map((scenario) => (
              <tr key={scenario.scenarioId}>
                <th scope="row">{scenario.label}</th>
                <td>{formatMinutes(scenario.summary.meanDelayMinutes)}</td>
                <td>{formatMinutes(scenario.summary.medianDelayMinutes)}</td>
                <td>{formatMinutes(scenario.summary.p90DelayMinutes)}</td>
                <td>{formatCount(scenario.summary.lateArrivals)}</td>
                <td>{formatCount(scenario.summary.excessMinutes)}</td>
                <td>{formatDelta(deltas.get(scenario.scenarioId)?.meanDelayDeltaMinutes)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <p className="panel__footnote">
          {formatCount(selected?.summary.arrivalCount)} modelled arrivals across{' '}
          {formatCount(selected?.summary.serviceCount)} synthetic services. Late means at least{' '}
          {scenarios.data.parameters?.lateThresholdMinutes ?? 1} minute of arrival delay.
        </p>
      </section>

      <section className="panel" aria-labelledby="scenario-assumptions-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">What the model assumes</p>
            <h2 id="scenario-assumptions-heading">Documented assumptions</h2>
          </div>
        </div>
        <ul className="reason-list">
          {(scenarios.data.assumptions || []).map((assumption) => (
            <li key={assumption}>{assumption}</li>
          ))}
        </ul>
        <p className="panel__footnote">
          Parameters: base {scenarios.data.parameters?.baseDelayMinutes} min, peak extra{' '}
          {scenarios.data.parameters?.peakExtraMinutes} min, carry-over{' '}
          {scenarios.data.parameters?.carryoverRatio}, cap{' '}
          {scenarios.data.parameters?.maximumDelayMinutes} min.
        </p>
      </section>

      <section className="panel" aria-labelledby="scenario-station-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Station impact</p>
            <h2 id="scenario-station-heading">Modelled delay by station</h2>
          </div>
          <label className="field">
            <span>Scenario</span>
            <select
              value={selected?.scenarioId || ''}
              onChange={(event) => setSelectedId(event.target.value)}
            >
              {scenarioList.map((scenario) => (
                <option key={scenario.scenarioId} value={scenario.scenarioId}>
                  {scenario.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {stationRows.length > 0 ? (
          <div className="table-scroll">
            <table className="services-table">
              <caption>Modelled arrival delay by station for {selected?.label}.</caption>
              <thead>
                <tr>
                  <th scope="col">Station</th>
                  <th scope="col">Samples</th>
                  <th scope="col">Median</th>
                  <th scope="col">P90</th>
                  <th scope="col">Max</th>
                </tr>
              </thead>
              <tbody>
                {stationRows.map((station) => (
                  <tr key={station.stationId}>
                    <th scope="row">{station.stationName}</th>
                    <td>{formatCount(station.sampleCount)}</td>
                    <td>{formatMinutes(station.medianDelayMinutes)}</td>
                    <td>{formatMinutes(station.p90DelayMinutes)}</td>
                    <td>{formatMinutes(station.maxDelayMinutes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="muted">No modelled station rows are available for this scenario.</p>
        )}

        <ul className="reason-list">
          {(scenarios.data.limitations || []).map((limitation) => (
            <li key={limitation}>{limitation}</li>
          ))}
        </ul>
        <p className="panel__footnote">
          Release <code>{meta?.releaseId}</code>. These figures are reproducible from the committed
          synthetic timetable and the documented parameters above.
        </p>
      </section>
    </div>
  );
}
