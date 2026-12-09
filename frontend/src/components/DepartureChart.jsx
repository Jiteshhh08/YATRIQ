import { EmptyState } from './ui.jsx';

export function DepartureChart({ series, directionLabel }) {
  if (!series || series.length === 0) {
    return <EmptyState title="No departures in this selection">Choose another direction or service date.</EmptyState>;
  }

  const maxCount = Math.max(...series.map((entry) => entry.count), 1);

  return (
    <figure className="chart-card">
      <figcaption>
        <h3>Scheduled departures by hour</h3>
        <p>
          Planned first departures for <strong>{directionLabel}</strong>. This describes the timetable, not
          delivered service.
        </p>
      </figcaption>

      <div className="chart" aria-hidden="true">
        <div className="chart__bars">
          {series.map((entry) => (
            <div key={entry.hour} className="chart__column">
              <span className="chart__value">{entry.count}</span>
              <span
                className="chart__bar"
                style={{ height: `${Math.max((entry.count / maxCount) * 100, 4)}%` }}
              />
            </div>
          ))}
        </div>
        <div className="chart__axis">
          {series.map((entry, index) => (
            <span key={entry.hour}>{index % 2 === 0 ? `${entry.hour}:00` : ''}</span>
          ))}
        </div>
      </div>

      <table className="sr-only">
        <caption>Scheduled departures by hour for {directionLabel}</caption>
        <thead>
          <tr>
            <th scope="col">Hour</th>
            <th scope="col">Departures</th>
          </tr>
        </thead>
        <tbody>
          {series.map((entry) => (
            <tr key={entry.hour}>
              <th scope="row">{entry.hour}:00</th>
              <td>{entry.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
