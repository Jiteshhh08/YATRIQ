import { formatShortDate } from '../format.js';

const DIRECTIONS = [
  { value: 'down', label: 'Down' },
  { value: 'up', label: 'Up' },
];

export function Filters({
  routes,
  routeId,
  onRouteChange,
  direction,
  onDirectionChange,
  availableDirections,
  serviceDates,
  serviceDate,
  onServiceDateChange,
  disabled,
}) {
  return (
    <form className="filters" onSubmit={(event) => event.preventDefault()} aria-label="Data filters">
      <div className="field">
        <label htmlFor="route-select">Corridor</label>
        <select
          id="route-select"
          value={routeId}
          onChange={(event) => onRouteChange(event.target.value)}
          disabled={disabled || routes.length === 0}
        >
          {routes.length === 0 ? <option value="">No routes loaded</option> : null}
          {routes.map((route) => (
            <option key={route.routeId} value={route.routeId}>
              {route.name}
            </option>
          ))}
        </select>
      </div>

      <fieldset className="field field--segmented">
        <legend>Direction</legend>
        <div className="segmented">
          {DIRECTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              className={direction === option.value ? 'segmented__option is-active' : 'segmented__option'}
              aria-pressed={direction === option.value}
              disabled={!availableDirections.includes(option.value)}
              onClick={() => onDirectionChange(option.value)}
            >
              {option.label}
            </button>
          ))}
        </div>
      </fieldset>

      <div className="field">
        <label htmlFor="date-select">Service date</label>
        <select
          id="date-select"
          value={serviceDate}
          onChange={(event) => onServiceDateChange(event.target.value)}
          disabled={disabled || serviceDates.length === 0}
        >
          {serviceDates.map((date) => (
            <option key={date} value={date}>
              {formatShortDate(date)}
            </option>
          ))}
        </select>
      </div>
    </form>
  );
}
