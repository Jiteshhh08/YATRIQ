import { directionLabel, formatMinutes, formatTime } from '../format.js';
import { EmptyState } from './ui.jsx';

export function ServicesTable({
  services,
  total,
  offset,
  limit,
  selectedServiceId,
  onSelect,
  onPrevious,
  onNext,
}) {
  if (!services || services.length === 0) {
    return <EmptyState title="No services match this selection">Try another direction or service date.</EmptyState>;
  }

  const firstRow = total === 0 ? 0 : offset + 1;
  const lastRow = offset + services.length;

  return (
    <div className="table-card">
      <div className="table-scroll">
        <table className="services-table">
          <caption className="sr-only">
            {services[0]?.dataType === 'observed'
              ? 'Observed historical services. Scheduled and observed times are distinguished in the detail panel.'
              : 'Scheduled services. Times are planned, not observed.'}{' '}
            Showing rows {firstRow} to {lastRow} of {total}.
          </caption>
          <thead>
            <tr>
              <th scope="col">Service</th>
              <th scope="col">Direction</th>
              <th scope="col">First departure</th>
              <th scope="col">Last arrival</th>
              <th scope="col">Journey</th>
              <th scope="col">Stations</th>
            </tr>
          </thead>
          <tbody>
            {services.map((service) => {
              const selected = service.serviceId === selectedServiceId;
              return (
                <tr key={service.serviceId} className={selected ? 'is-selected' : undefined}>
                  <td>
                    <button
                      type="button"
                      className="link-button"
                      aria-current={selected ? 'true' : undefined}
                      onClick={() => onSelect(service.serviceId)}
                    >
                      {service.serviceId}
                    </button>
                    <span className="type-chip">
                      {service.dataType === 'observed' ? 'observed' : 'scheduled'}
                    </span>
                  </td>
                  <td>{directionLabel(service.direction, service.towards)}</td>
                  <td>
                    <time dateTime={service.firstDeparture}>{formatTime(service.firstDeparture)}</time>
                  </td>
                  <td>
                    <time dateTime={service.lastArrival}>{formatTime(service.lastArrival)}</time>
                    {service.firstDeparture &&
                    service.lastArrival &&
                    service.firstDeparture.slice(0, 10) !== service.lastArrival.slice(0, 10) ? (
                      <span className="next-day"> +1 day</span>
                    ) : null}
                  </td>
                  <td>{formatMinutes(service.durationMinutes)}</td>
                  <td>{service.stationCount}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="pagination">
        <p>
          Showing <strong>{firstRow}</strong>–<strong>{lastRow}</strong> of <strong>{total}</strong>
        </p>
        <div className="pagination__buttons">
          <button type="button" className="button" onClick={onPrevious} disabled={offset === 0}>
            Previous
          </button>
          <button type="button" className="button" onClick={onNext} disabled={lastRow >= total}>
            Next
          </button>
        </div>
      </div>
    </div>
  );
}
