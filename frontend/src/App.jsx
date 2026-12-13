import { useEffect, useMemo, useState } from 'react';

import { useApi } from './hooks/useApi.js';
import { buildHourSeries, directionLabel, formatCount, formatMinutes, formatTime } from './format.js';
import { DataBanner } from './components/DataBanner.jsx';
import { DelayPanel } from './components/DelayPanel.jsx';
import { DepartureChart } from './components/DepartureChart.jsx';
import { Filters } from './components/Filters.jsx';
import { MethodologyPanel } from './components/MethodologyPanel.jsx';
import { PredictionPanel } from './components/PredictionPanel.jsx';
import { ScenarioPanel } from './components/ScenarioPanel.jsx';
import { ServiceDetail } from './components/ServiceDetail.jsx';
import { ServicesTable } from './components/ServicesTable.jsx';
import { StationStrip } from './components/StationStrip.jsx';
import { Tabs } from './components/Tabs.jsx';
import { ErrorState, LoadingBlock, StatusBadge } from './components/ui.jsx';

const PAGE_SIZE = 25;

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'timetable', label: 'Timetable' },
  { id: 'analytics', label: 'Analytics' },
  { id: 'whatif', label: 'What-if' },
  { id: 'prediction', label: 'Prediction' },
  { id: 'method', label: 'Method' },
];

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

function Kpi({ label, value, hint, tone = 'default' }) {
  return (
    <div className={`kpi kpi--${tone}`}>
      <dt>{label}</dt>
      <dd>{value}</dd>
      {hint ? <p className="kpi__hint">{hint}</p> : null}
    </div>
  );
}

function Overview({ schedule, stations, meta, direction, routeName }) {
  const metrics = schedule.data?.metrics;

  if (schedule.loading && !metrics) {
    return <LoadingBlock label="Loading schedule summary" rows={4} />;
  }
  if (schedule.error) {
    return <ErrorState error={schedule.error} onRetry={schedule.reload} />;
  }

  const headway = metrics?.headwayMinutes;
  const journey = metrics?.journeyMinutes;

  return (
    <div className="stack stack--loose">
      <section className="panel" aria-labelledby="overview-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Planned service</p>
            <h2 id="overview-heading">{routeName || 'Corridor'}</h2>
          </div>
          <StatusBadge tone={meta?.dataType === 'observed' ? 'observed' : 'scheduled'}>
            {directionLabel(direction)}
          </StatusBadge>
        </div>

        <dl className="kpi-grid">
          <Kpi
            label="Scheduled services"
            value={formatCount(metrics?.sampleCount)}
            hint={schedule.data?.serviceDate ? `On ${schedule.data.serviceDate}` : 'All service dates'}
          />
          <Kpi
            label="Stations"
            value={formatCount(stations.data?.stationCount)}
            hint="Ordered stops in this direction"
          />
          <Kpi
            label="Median headway"
            value={headway ? formatMinutes(headway.medianMinutes) : '—'}
            hint={headway ? `${headway.sampleCount} scheduled gaps` : 'Not enough services'}
          />
          <Kpi
            label="Journey time"
            value={journey ? formatMinutes(journey.medianMinutes) : '—'}
            hint="Scheduled, door to door"
          />
          <Kpi
            label="Observed events"
            value={formatCount(meta?.observedEventCount)}
            hint={
              meta?.dataType === 'observed'
                ? 'Third-party historical arrivals'
                : 'No actual running data'
            }
            tone={meta?.dataType === 'observed' ? 'default' : 'warning'}
          />
        </dl>

        <p className="panel__footnote">
          First scheduled departure {formatTime(metrics?.firstDeparture)} · last scheduled arrival{' '}
          {formatTime(metrics?.lastArrival)}. Headways are gaps between planned first departures, not a
          reliability measure.
        </p>
      </section>

      <div className="split">
        <DepartureChart
          series={buildHourSeries(metrics?.departuresByHour)}
          directionLabel={directionLabel(direction)}
        />
        {stations.error ? (
          <ErrorState error={stations.error} compact onRetry={stations.reload} />
        ) : (
          <StationStrip
            stations={stations.data?.stations}
            direction={stations.data?.direction || direction}
            towards={stations.data?.stations?.at(-1)?.name}
          />
        )}
      </div>
    </div>
  );
}

function Timetable({
  services,
  pagination,
  onOffsetChange,
  selectedServiceId,
  onSelect,
  detail,
  routeName,
  direction,
  dataType,
}) {
  const observed = dataType === 'observed';
  return (
    <div className="timetable-layout">
      <section className="panel panel--wide" aria-labelledby="timetable-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">{observed ? 'Observed historical services' : 'Scheduled timetable'}</p>
            <h2 id="timetable-heading">{routeName || 'Services'}</h2>
          </div>
          <StatusBadge tone={observed ? 'observed' : 'scheduled'}>
            {directionLabel(direction)}
          </StatusBadge>
        </div>

        {services.loading && !pagination ? (
          <LoadingBlock label="Loading services" rows={5} />
        ) : services.error ? (
          <ErrorState error={services.error} onRetry={services.reload} />
        ) : (
          <ServicesTable
            services={services.data?.services}
            total={pagination?.total ?? 0}
            offset={pagination?.offset ?? 0}
            limit={pagination?.limit ?? PAGE_SIZE}
            selectedServiceId={selectedServiceId}
            onSelect={onSelect}
            onPrevious={() => onOffsetChange(Math.max(0, (pagination?.offset ?? 0) - PAGE_SIZE))}
            onNext={() => onOffsetChange((pagination?.offset ?? 0) + PAGE_SIZE)}
          />
        )}
      </section>

      <ServiceDetail serviceId={selectedServiceId} detail={detail} onClose={() => onSelect(null)} />
    </div>
  );
}

export function App() {
  const meta = useApi('/api/v1/meta');
  const routes = useApi('/api/v1/routes');

  const [routeId, setRouteId] = useState('');
  const [direction, setDirection] = useState('down');
  const [serviceDate, setServiceDate] = useState('');
  const [activeTab, setActiveTab] = useState('overview');
  const [offset, setOffset] = useState(0);
  const [selectedServiceId, setSelectedServiceId] = useState(null);

  const routeList = routes.data?.routes || [];
  const serviceDates = meta.data?.serviceDates || [];

  useEffect(() => {
    if (routeId || routeList.length === 0) return;
    const first = routeList[0];
    setRouteId(first.routeId);
    setDirection(first.directions?.[0]?.direction || 'down');
  }, [routeList, routeId]);

  useEffect(() => {
    if (serviceDate || serviceDates.length === 0) return;
    setServiceDate(serviceDates[0]);
  }, [serviceDates, serviceDate]);

  useEffect(() => {
    setOffset(0);
    setSelectedServiceId(null);
  }, [routeId, direction, serviceDate]);

  const activeRoute = routeList.find((route) => route.routeId === routeId);
  const availableDirections = useMemo(
    () => (activeRoute?.directions || []).map((item) => item.direction),
    [activeRoute],
  );

  useEffect(() => {
    if (availableDirections.length > 0 && !availableDirections.includes(direction)) {
      setDirection(availableDirections[0]);
    }
  }, [availableDirections, direction]);

  const filters = { routeId, direction, serviceDate };

  const schedule = useApi(
    routeId ? `/api/v1/analytics/schedule${queryString(filters)}` : null,
  );
  const stations = useApi(
    routeId ? `/api/v1/routes/${encodeURIComponent(routeId)}/stations${queryString({ direction })}` : null,
  );
  const services = useApi(
    routeId
      ? `/api/v1/services${queryString({ ...filters, limit: PAGE_SIZE, offset })}`
      : null,
  );
  const detail = useApi(
    selectedServiceId ? `/api/v1/services/${encodeURIComponent(selectedServiceId)}/events` : null,
  );
  const delays = useApi(
    routeId ? `/api/v1/analytics/delays${queryString({ routeId })}` : null,
    { enabled: activeTab === 'analytics' },
  );
  const scenarios = useApi(
    routeId ? `/api/v1/analytics/scenarios${queryString({ routeId })}` : null,
    { enabled: activeTab === 'whatif' },
  );
  const mlHealth = useApi('/api/v1/ml/health', { enabled: activeTab === 'prediction' });

  if (meta.loading && !meta.data) {
    return (
      <main className="app">
        <LoadingBlock label="Loading YATRIQ" rows={5} />
      </main>
    );
  }

  if (meta.error) {
    return (
      <main className="app">
        <ErrorState
          error={meta.error}
          onRetry={meta.reload}
        />
        <p className="muted">
          The dashboard needs the YATRIQ API at <code>/api/v1</code>. Start it with{' '}
          <code>npm run dev:backend</code>.
        </p>
      </main>
    );
  }

  const pagination = services.data?.pagination;

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <p className="brand__mark">YATRIQ</p>
          <p className="brand__subtitle">Mumbai suburban railway delay intelligence · research prototype</p>
        </div>
        <p className="app-header__note">
          {meta.data?.dataType === 'observed'
            ? 'Third-party historical observations · Not live · Not official'
            : 'Scheduled timetables only · Not a live train tracker'}
        </p>
      </header>

      <main>
        <DataBanner meta={meta.data} />

        <div className="toolbar">
          <Filters
            routes={routeList}
            routeId={routeId}
            onRouteChange={setRouteId}
            direction={direction}
            onDirectionChange={setDirection}
            availableDirections={availableDirections}
            serviceDates={serviceDates}
            serviceDate={serviceDate}
            onServiceDateChange={setServiceDate}
            disabled={routes.loading}
          />
        </div>

        <Tabs tabs={TABS} activeTab={activeTab} onChange={setActiveTab} label="Dashboard sections" />

        <div id={`panel-${activeTab}`} role="tabpanel" aria-labelledby={`tab-${activeTab}`}>
          {activeTab === 'overview' ? (
            <Overview
              schedule={schedule}
              stations={stations}
              meta={meta.data}
              direction={direction}
              routeName={activeRoute?.name}
            />
          ) : null}

          {activeTab === 'timetable' ? (
            <Timetable
              services={services}
              pagination={pagination}
              onOffsetChange={setOffset}
              selectedServiceId={selectedServiceId}
              onSelect={setSelectedServiceId}
              detail={detail}
              routeName={activeRoute?.name}
              direction={direction}
              dataType={meta.data.dataType}
            />
          ) : null}

          {activeTab === 'analytics' ? <DelayPanel delays={delays} /> : null}

          {activeTab === 'whatif' ? (
            <ScenarioPanel
              scenarios={scenarios}
              meta={meta.data}
              routeName={activeRoute?.name}
            />
          ) : null}

          {activeTab === 'prediction' ? (
            <PredictionPanel
              meta={meta.data}
              mlHealth={mlHealth}
              routeId={routeId}
              direction={direction}
              serviceDate={serviceDate}
            />
          ) : null}

          {activeTab === 'method' ? <MethodologyPanel meta={meta.data} /> : null}
        </div>

        {activeTab !== 'overview' && activeTab !== 'timetable' ? null : (
          <p className="app-note">
            {meta.data?.dataType === 'observed'
              ? 'Observed arrivals are third-party historical records. A missing observed value means no report was available, not that the train ran on time.'
              : 'Every time shown is a planned value from the release. Selecting a service never implies it ran on time.'}
          </p>
        )}
      </main>

      <footer className="app-footer">
        <p>
          YATRIQ prototype · data release <code>{meta.data.releaseId}</code> · observed events{' '}
          {formatCount(meta.data.observedEventCount)}
        </p>
      </footer>
    </div>
  );
}

export default App;
