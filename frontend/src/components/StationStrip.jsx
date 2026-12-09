import { directionLabel } from '../format.js';
import { EmptyState } from './ui.jsx';

export function StationStrip({ stations, direction, towards }) {
  if (!stations || stations.length === 0) {
    return <EmptyState title="No stations for this selection">The release has no ordered stations for this direction.</EmptyState>;
  }

  return (
    <section className="station-strip-card" aria-labelledby="station-strip-heading">
      <div className="section-heading">
        <h3 id="station-strip-heading">Corridor order</h3>
        <p>{directionLabel(direction, towards)}</p>
      </div>
      <ol className="station-strip">
        {stations.map((station) => (
          <li key={station.stationId} className="station-strip__item">
            <span className="station-strip__index">{station.stationSequence}</span>
            <span>{station.name}</span>
            {station.stationSequence < stations.length ? (
              <span className="station-strip__arrow" aria-hidden="true">
                →
              </span>
            ) : null}
          </li>
        ))}
      </ol>
    </section>
  );
}
