import { formatCount, formatShortDate, shortChecksum } from '../format.js';
import { StatusBadge } from './ui.jsx';

function DetailRow({ label, children }) {
  return (
    <div className="detail-row">
      <dt>{label}</dt>
      <dd>{children ?? '—'}</dd>
    </div>
  );
}

export function MethodologyPanel({ meta }) {
  if (!meta) return null;

  const source = meta.source || {};
  const counts = meta.counts || {};
  const observed = meta.dataType === 'observed';

  return (
    <div className="stack stack--loose">
      <section className="panel" aria-labelledby="provenance-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Data provenance</p>
            <h2 id="provenance-heading">Where this data comes from</h2>
          </div>
          <StatusBadge tone={observed ? 'observed' : meta.isSynthetic ? 'synthetic' : 'scheduled'}>
            {observed ? 'THIRD-PARTY OBSERVED' : meta.isSynthetic ? 'SYNTHETIC' : 'SCHEDULED'}
          </StatusBadge>
        </div>

        <dl className="detail-list">
          <DetailRow label="Release">{meta.releaseId}</DetailRow>
          <DetailRow label="Schema version">{meta.schemaVersion}</DetailRow>
          <DetailRow label="Publisher">{source.publisher}</DetailRow>
          <DetailRow label="Provenance">{source.provenance}</DetailRow>
          <DetailRow label="Licence">{source.licence}</DetailRow>
          <DetailRow label="Geographic coverage">{source.geographicCoverage}</DetailRow>
          <DetailRow label="Time range">{source.timeRange}</DetailRow>
          <DetailRow label="Granularity">{source.granularity}</DetailRow>
          <DetailRow label="Actual or scheduled">{source.actualOrScheduled}</DetailRow>
          <DetailRow label="Retrieved on">
            {source.retrievedOn ? formatShortDate(source.retrievedOn) : 'Not applicable (generated)'}
          </DetailRow>
          <DetailRow label="Dataset checksum">
            <code title={meta.datasetChecksum}>{shortChecksum(meta.datasetChecksum)}</code>
          </DetailRow>
        </dl>
      </section>

      <section className="panel" aria-labelledby="counts-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Release contents</p>
            <h2 id="counts-heading">Row counts</h2>
          </div>
          <StatusBadge tone="muted">QUALITY: {meta.qualityStatus || 'unknown'}</StatusBadge>
        </div>

        <dl className="metric-grid">
          <div className="metric">
            <dt>Routes</dt>
            <dd>{formatCount(counts.routeCount)}</dd>
          </div>
          <div className="metric">
            <dt>Stations</dt>
            <dd>{formatCount(counts.stationCount)}</dd>
          </div>
          <div className="metric">
            <dt>Scheduled services</dt>
            <dd>{formatCount(counts.serviceCount)}</dd>
          </div>
          <div className="metric">
            <dt>Scheduled events</dt>
            <dd>{formatCount(counts.rowCount)}</dd>
          </div>
          <div className="metric">
            <dt>{observed ? 'Observed arrival labels' : 'Observed events'}</dt>
            <dd>{formatCount(counts.observedEventCount)}</dd>
          </div>
        </dl>
      </section>

      <section className="panel" aria-labelledby="limits-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Honest limits</p>
            <h2 id="limits-heading">What this build does not do</h2>
          </div>
        </div>

        {Array.isArray(meta.limitations) && meta.limitations.length > 0 ? (
          <ul className="reason-list">
            {meta.limitations.map((limitation) => (
              <li key={limitation}>{limitation}</li>
            ))}
          </ul>
        ) : (
          <p className="muted">No limitations were recorded for this release.</p>
        )}

        <ul className="reason-list">
          <li>No live train positions, signalling feeds, or infrastructure integration.</li>
          <li>
            {observed
              ? 'Observed delays are third-party historical records, not official or live data.'
              : 'No delay, reliability, or punctuality claims from scheduled times.'}
          </li>
          <li>No full-network coverage: only the corridor present in this release.</li>
        </ul>
      </section>
    </div>
  );
}
