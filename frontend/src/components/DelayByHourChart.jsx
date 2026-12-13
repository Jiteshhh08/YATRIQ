import { formatCount, formatMinutes } from '../format.js';
import { EmptyState } from './ui.jsx';

export function DelayByHourChart({ series }) {
  if (!series || series.length === 0) {
    return (
      <EmptyState title="No hourly delay samples">
        No observed arrival falls into the selected hour buckets.
      </EmptyState>
    );
  }

  const maxDelay = Math.max(
    ...series.map((entry) => Number(entry.p90Delay ?? entry.medianDelay) || 0),
    1,
  );

  return (
    <figure className="chart-card">
      <figcaption>
        <h3>Median observed delay by scheduled hour</h3>
        <p>
          Bars show the median observed arrival delay for each scheduled hour. Sample counts are
          listed below; hours with few reports are not reliable estimates.
        </p>
      </figcaption>

      <div className="chart" aria-hidden="true">
        <div className="chart__bars">
          {series.map((entry) => {
            const median = Number(entry.medianDelay) || 0;
            return (
              <div key={entry.hour} className="chart__column">
                <span className="chart__value">{median}</span>
                <span
                  className="chart__bar chart__bar--delay"
                  style={{ height: `${Math.max((median / maxDelay) * 100, 4)}%` }}
                />
              </div>
            );
          })}
        </div>
        <div className="chart__axis">
          {series.map((entry, index) => (
            <span key={entry.hour}>{index % 2 === 0 ? `${entry.hour}:00` : ''}</span>
          ))}
        </div>
      </div>

      <table className="sr-only">
        <caption>Observed arrival delay by scheduled hour</caption>
        <thead>
          <tr>
            <th scope="col">Hour</th>
            <th scope="col">Samples</th>
            <th scope="col">Median delay</th>
            <th scope="col">P90 delay</th>
          </tr>
        </thead>
        <tbody>
          {series.map((entry) => (
            <tr key={entry.hour}>
              <th scope="row">{entry.hour}:00</th>
              <td>{formatCount(entry.sampleCount)}</td>
              <td>{formatMinutes(entry.medianDelay)}</td>
              <td>{formatMinutes(entry.p90Delay)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
