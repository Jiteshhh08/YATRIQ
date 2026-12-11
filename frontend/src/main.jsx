import React, { useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const sources = [
  {
    name: 'Western Railway timetable',
    publisher: 'Western Railway',
    category: 'Timetable',
    status: 'Schedule only',
    detail: 'Mumbai suburban services; the reviewed timetable is effective 1 May 2026.',
    note: 'Useful for station order and scheduled times. It does not provide actual running observations.',
  },
  {
    name: 'Central Railway timetable',
    publisher: 'Central Railway',
    category: 'Timetable',
    status: 'Schedule only',
    detail: 'Main Line and Harbour Line timetable material with varying effective dates.',
    note: 'Actual-running events are not included in the reviewed timetable pages.',
  },
  {
    name: 'Indian Railway delays',
    publisher: 'Hugging Face · pjay-in',
    category: 'Delay records',
    status: 'Coverage unverified',
    detail: 'Published schema includes scheduled and actual timestamps; Mumbai local coverage is unverified.',
    note: 'Reported and estimated times must be separated. Collection and reuse terms for NTES-derived records need confirmation.',
  },
  {
    name: 'RSTGCN railway dataset',
    publisher: 'Research authors',
    category: 'Research dataset',
    status: 'Coverage unverified',
    detail: 'Indian railway network data and September 2024 train-level schedule and delay tables.',
    note: 'Mumbai suburban services and dataset licence were not verified in the reviewed materials.',
  },
  {
    name: 'OpenStreetMap India extract',
    publisher: 'Geofabrik / OpenStreetMap',
    category: 'Geographic reference',
    status: 'Reference only',
    detail: 'India-wide geographic data under ODbL 1.0.',
    note: 'May support station geography; it does not contain train-running observations.',
  },
  {
    name: 'IMD API reference',
    publisher: 'India Meteorological Department',
    category: 'Weather reference',
    status: 'Access unverified',
    detail: 'Potential weather context source; historical access and terms were not confirmed.',
    note: 'Weather data cannot replace railway actual-running labels.',
  },
];

const navItems = [
  { id: 'overview', label: 'Overview', icon: 'grid' },
  { id: 'corridors', label: 'Corridors', icon: 'route' },
  { id: 'sources', label: 'Data sources', icon: 'layers', count: '06' },
  { id: 'readiness', label: 'Model readiness', icon: 'pulse' },
];

function Icon({ name, size = 18 }) {
  const shared = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true };
  const paths = {
    grid: <><rect x="3.5" y="3.5" width="7" height="7" rx="1.5" /><rect x="13.5" y="3.5" width="7" height="7" rx="1.5" /><rect x="3.5" y="13.5" width="7" height="7" rx="1.5" /><rect x="13.5" y="13.5" width="7" height="7" rx="1.5" /></>,
    route: <><circle cx="6" cy="18" r="2.5" /><circle cx="18" cy="6" r="2.5" /><path d="M8.5 18h2a3 3 0 0 0 3-3v-1a3 3 0 0 1 3-3h1" /></>,
    layers: <><path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 12 9 5 9-5M3 16l9 5 9-5" /></>,
    pulse: <><path d="M3 12h4l2.3-7 4.4 14 2.3-7H21" /></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8" /><path d="m16 16 4.5 4.5" /></>,
    arrow: <><path d="M5 12h14m-6-6 6 6-6 6" /></>,
    chevron: <path d="m9 18 6-6-6-6" />,
    clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3.2 2" /></>,
    shield: <><path d="M12 3 19 6v5c0 4.8-3 8-7 10-4-2-7-5.2-7-10V6l7-3Z" /><path d="m9 12 2 2 4-4" /></>,
  };
  return <svg {...shared}>{paths[name]}</svg>;
}

function Status({ children, tone = 'neutral' }) {
  return <span className={`status status-${tone}`}><span className="status-dot" />{children}</span>;
}

function App() {
  const [page, setPage] = useState('overview');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [search, setSearch] = useState('');
  const [expandedSource, setExpandedSource] = useState(null);
  const filteredSources = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return sources;
    return sources.filter((source) => `${source.name} ${source.publisher} ${source.category} ${source.status}`.toLowerCase().includes(query));
  }, [search]);

  const currentPage = navItems.find((item) => item.id === page) ?? navItems[0];
  const showSources = page === 'overview' || page === 'sources';

  return (
    <div className={`app-shell ${sidebarCollapsed ? 'sidebar-is-collapsed' : ''}`}>
      <aside className="sidebar">
        <div className="brand-head">
          <a className="brand" href="#overview" onClick={() => setPage('overview')} aria-label="YATRIQ home">
            <span className="brand-mark">Y</span>
            <span className="brand-copy"><strong>YATRIQ</strong><small>RAIL INTELLIGENCE</small></span>
          </a>
          <button className="sidebar-toggle" type="button" onClick={() => setSidebarCollapsed(!sidebarCollapsed)} aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'} title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
            <span className="toggle-glyph">{sidebarCollapsed ? '›' : '‹'}</span>
          </button>
        </div>

        <div className="workspace-label">WORKSPACE</div>
        <div className="workspace-switch" title="Mumbai suburban research workspace"><span className="workspace-avatar">M</span><span><strong>Mumbai suburban</strong><small>Research workspace</small></span></div>

        <div className="nav-label">ANALYSE</div>
        <nav className="side-nav" aria-label="Main navigation">
          {navItems.map((item) => (
            <button key={item.id} type="button" className={`nav-item ${page === item.id ? 'active' : ''}`} onClick={() => setPage(item.id)} aria-current={page === item.id ? 'page' : undefined} title={sidebarCollapsed ? item.label : undefined}>
              <Icon name={item.icon} /><span className="nav-text">{item.label}</span>{item.count && <span className="nav-count">{item.count}</span>}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-rule" />
          <div className="integrity-note"><span className="integrity-icon"><Icon name="shield" size={16} /></span><span><strong>Evidence first</strong><small>Schedules and observations stay separate.</small></span></div>
          <div className="profile"><div className="profile-avatar">Y</div><div><strong>YATRIQ research</strong><small>Local prototype</small></div></div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><Icon name="chevron" size={14} /><strong>{currentPage.label}</strong></div>
          <div className="topbar-right"><Status tone="warm">Phase 0 · feasibility</Status><span className="topbar-divider" /><span className="updated"><Icon name="clock" size={15} /> Audit updated Dec 9, 2026</span></div>
        </header>

        <div className="content-wrap">
          {page === 'overview' && <>
            <section className="welcome-row">
              <div><div className="eyebrow"><span className="eyebrow-line" /> MUMBAI SUBURBAN RAILWAYS</div><h1>Clarity starts<br className="mobile-break" /> with the data.</h1><p className="welcome-copy">A focused view of what we know, what still needs validation, and what’s ready to analyse.</p></div>
              <a className="button button-primary" href="/PHASE_0_AUDIT.md">Read Phase 0 audit <Icon name="arrow" size={16} /></a>
            </section>

            <section className="metrics-grid" aria-label="Project status">
              <article className="metric-card"><div className="metric-top"><span>Sources reviewed</span><span className="metric-icon coral"><Icon name="layers" size={17} /></span></div><div className="metric-value">06</div><div className="metric-foot"><span className="metric-note">Official, research & reference</span></div></article>
              <article className="metric-card"><div className="metric-top"><span>Approved datasets</span><span className="metric-icon slate"><Icon name="shield" size={17} /></span></div><div className="metric-value">00</div><div className="metric-foot"><span className="metric-note">No source passed validation</span></div></article>
              <article className="metric-card"><div className="metric-top"><span>Verified local observations</span><span className="metric-icon sand"><Icon name="pulse" size={17} /></span></div><div className="metric-value">—</div><div className="metric-foot"><span className="metric-note">Not established from inspected records</span></div></article>
              <article className="metric-card metric-card-status"><div className="metric-top"><span>Prediction readiness</span><span className="metric-icon coral"><Icon name="route" size={17} /></span></div><div className="metric-status-title">Not ready</div><div className="metric-foot"><span className="metric-dot" /> <span className="metric-note">Waiting on verified running data</span></div></article>
            </section>

            <section className="readiness-card">
              <div className="readiness-symbol"><Icon name="pulse" size={23} /></div>
              <div className="readiness-main"><div className="readiness-kicker">CURRENT DECISION <Status tone="warm">Prediction unavailable</Status></div><h2>No corridor is prediction-ready yet.</h2><p>The reviewed sources do not establish actual Mumbai suburban runs matched to the right scheduled events and timetable version. YATRIQ is keeping prediction off until that evidence is available.</p><button className="text-link" type="button" onClick={() => setPage('readiness')}>See what’s needed <Icon name="arrow" size={15} /></button></div>
              <div className="readiness-aside"><span>Next milestone</span><strong>Verify one corridor</strong><small>Coverage · terms · event matching</small></div>
            </section>

            <section className="section-heading"><div><div className="eyebrow eyebrow-small">SOURCE REGISTER</div><h2>What we’ve reviewed</h2></div><button className="button button-secondary" type="button" onClick={() => setPage('sources')}>View all sources <Icon name="arrow" size={15} /></button></section>
            <SourceList items={sources.slice(0, 4)} expandedSource={expandedSource} setExpandedSource={setExpandedSource} compact />
          </>}

          {page === 'sources' && <>
            <section className="page-intro"><div className="eyebrow"><span className="eyebrow-line" /> DATA PROVENANCE</div><h1>Source register</h1><p>Every source has a clear role. A timetable describes planned service; it does not count as an actual-running observation.</p></section>
            <div className="source-toolbar"><div className="search-box"><Icon name="search" size={17} /><input aria-label="Search data sources" placeholder="Search sources or publishers" value={search} onChange={(event) => setSearch(event.target.value)} /></div><span className="result-count">{filteredSources.length} sources reviewed</span></div>
            <SourceList items={filteredSources} expandedSource={expandedSource} setExpandedSource={setExpandedSource} />
            {filteredSources.length === 0 && <div className="empty-search">No sources match “{search}”. Try a publisher or source type.</div>}
            <p className="source-footnote"><span className="footnote-dot" /> Source-level review only. Candidate records have not been downloaded or independently quality-checked.</p>
          </>}

          {page === 'corridors' && <>
            <section className="page-intro"><div className="eyebrow"><span className="eyebrow-line" /> CORRIDOR COVERAGE</div><h1>Corridors</h1><p>Corridors are selected from verified event coverage, not from timetable availability alone.</p></section>
            <section className="empty-panel"><div className="empty-illustration"><div className="rail-line rail-one" /><div className="rail-line rail-two" /><span className="station station-a" /><span className="station station-b" /><span className="station station-c" /><span className="station station-d" /></div><Status tone="warm">No corridor approved</Status><h2>There isn’t enough evidence to compare corridors.</h2><p>We’ll list a corridor here after actual-running records, source terms, date coverage, and timetable matching have been verified.</p><button type="button" className="button button-secondary" onClick={() => setPage('sources')}>Review candidate sources <Icon name="arrow" size={15} /></button></section>
          </>}

          {page === 'readiness' && <>
            <section className="page-intro"><div className="eyebrow"><span className="eyebrow-line" /> MODEL GATE</div><h1>Prediction readiness</h1><p>YATRIQ only estimates delay after a dataset supports a valid, measurable target.</p></section>
            <section className="gate-card"><div className="gate-top"><div className="gate-mark"><Icon name="shield" size={22} /></div><Status tone="warm">No-go for supervised prediction</Status></div><h2>Actual-running labels aren’t verified.</h2><p className="gate-copy">Without observed arrival or departure times matched to the corresponding scheduled events, model training and evaluation would not be trustworthy.</p><div className="gate-steps"><div className="gate-step"><span className="step-number">01</span><div><strong>Confirm permitted source</strong><small>Publisher, collection method, reuse terms</small></div><span className="step-state">In review</span></div><div className="gate-step"><span className="step-number">02</span><div><strong>Verify Mumbai local coverage</strong><small>Train run, station sequence, direction and date</small></div><span className="step-state">Unverified</span></div><div className="gate-step"><span className="step-number">03</span><div><strong>Match schedule and observed events</strong><small>Record timetable version and quality results</small></div><span className="step-state">Not started</span></div></div><a className="button button-primary" href="/PHASE_0_AUDIT.md">Open audit details <Icon name="arrow" size={15} /></a></section>
          </>}
        </div>
        <footer className="footer"><span>YATRIQ <span className="footer-sep">/</span> Research prototype</span><span><span className="footer-live-dot" /> Evidence-led · Non-operational</span></footer>
      </main>
    </div>
  );
}

function SourceList({ items, expandedSource, setExpandedSource, compact = false }) {
  return <div className={`source-list ${compact ? 'source-list-compact' : ''}`}>
    <div className="source-list-head"><span>Source</span><span>Type</span><span>Review status</span><span /></div>
    {items.map((source) => {
      const expanded = expandedSource === source.name;
      const tone = source.status === 'Schedule only' ? 'cool' : source.status === 'Reference only' ? 'neutral' : 'warm';
      return <article key={source.name} className={`source-row-wrap ${expanded ? 'expanded' : ''}`}>
        <button type="button" className="source-row" onClick={() => setExpandedSource(expanded ? null : source.name)} aria-expanded={expanded}>
          <span className="source-identity"><span className={`source-badge ${source.category === 'Timetable' ? 'badge-schedule' : source.category === 'Delay records' ? 'badge-delay' : 'badge-reference'}`}><Icon name={source.category === 'Timetable' ? 'route' : source.category === 'Delay records' ? 'pulse' : 'layers'} size={16} /></span><span><strong>{source.name}</strong><small>{source.publisher}</small></span></span>
          <span className="source-type">{source.category}</span>
          <span><Status tone={tone}>{source.status}</Status></span>
          <span className={`row-chevron ${expanded ? 'rotated' : ''}`}><Icon name="chevron" size={16} /></span>
        </button>
        {expanded && <div className="source-detail"><p>{source.detail}</p><div><strong>Audit note</strong><span>{source.note}</span></div></div>}
      </article>;
    })}
  </div>;
}

createRoot(document.getElementById('root')).render(<App />);
