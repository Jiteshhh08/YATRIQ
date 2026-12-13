import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { App } from '../App.jsx';
import { installFetchMock, installObservedFetchMock, installScheduledFetchMock } from './fixtures.js';

function openTab(name) {
  fireEvent.click(screen.getByRole('tab', { name }));
}

describe('YATRIQ dashboard', () => {
  beforeEach(() => {
    installFetchMock();
  });

  afterEach(() => {
    delete global.fetch;
  });

  it('labels the release as synthetic and never as live', async () => {
    render(<App />);

    expect(await screen.findByText('SYNTHETIC SCHEDULED DATA')).toBeInTheDocument();
    expect(screen.getByText('NO OBSERVED EVENTS')).toBeInTheDocument();
    expect(screen.getByText('PREDICTION DISABLED')).toBeInTheDocument();
    expect(screen.getByText(/not a live train tracker/i)).toBeInTheDocument();
    expect(screen.getByText(/must not be read as live or historical performance/i)).toBeInTheDocument();
  });

  it('shows the schedule summary from the API', async () => {
    render(<App />);

    expect(await screen.findByText('Median headway')).toBeInTheDocument();
    expect(await screen.findByText('7 min')).toBeInTheDocument();
    expect(screen.getByText('49 min')).toBeInTheDocument();
    expect(screen.getByText('Scheduled departures by hour')).toBeInTheDocument();
    expect(screen.getByText('Observed events')).toBeInTheDocument();
    expect(await screen.findByText('Churchgate')).toBeInTheDocument();
  });

  it('browses services and reveals scheduled station events', async () => {
    render(<App />);
    await screen.findByText('SYNTHETIC SCHEDULED DATA');

    openTab('Timetable');

    const serviceButton = await screen.findByRole('button', { name: 'SYN-WR-DOWN-0001' });
    fireEvent.click(serviceButton);

    expect(await screen.findByText(/These are scheduled times only/i)).toBeInTheDocument();
    expect(screen.getByText('Andheri')).toBeInTheDocument();
    expect(screen.getByText('Origin')).toBeInTheDocument();
    expect(screen.getByText('Terminus')).toBeInTheDocument();
  });

  it('withholds delay statistics instead of deriving them from the timetable', async () => {
    render(<App />);
    await screen.findByText('SYNTHETIC SCHEDULED DATA');

    openTab('Analytics');

    expect(await screen.findByText('No validated observed data')).toBeInTheDocument();
    expect(
      screen.getByText(/Delay statistics are not estimated from scheduled times/i),
    ).toBeInTheDocument();
    expect(screen.getAllByText('Not available')).toHaveLength(3);
    expect(screen.getByText('NOT AVAILABLE')).toBeInTheDocument();
  });

  it('shows a clearly labelled synthetic what-if comparison', async () => {
    render(<App />);
    await screen.findByText('SYNTHETIC SCHEDULED DATA');

    openTab('What-if');

    expect(await screen.findByText(/What-if scenarios/)).toBeInTheDocument();
    expect(screen.getAllByText('SIMULATION ONLY').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Generated assumptions/)).toBeInTheDocument();
    expect(screen.getAllByText('No incident').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('5-minute incident').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Documented assumptions')).toBeInTheDocument();
    expect(screen.getByText('Modelled delay by station')).toBeInTheDocument();
    expect(screen.getAllByText('Dadar').length).toBeGreaterThanOrEqual(1);
  });

  it('keeps what-if scenarios unavailable for a real scheduled release', async () => {
    installScheduledFetchMock();
    render(<App />);
    await screen.findByText('SCHEDULED DATA');

    openTab('What-if');

    expect(await screen.findByText('No scenario report is shown')).toBeInTheDocument();
    expect(screen.getByText(/labelled synthetic release/i)).toBeInTheDocument();
    expect(screen.getByText('NOT AVAILABLE')).toBeInTheDocument();
  });

  it('runs a clearly labelled simulation prediction', async () => {
    render(<App />);
    await screen.findByText('SYNTHETIC SCHEDULED DATA');

    openTab('Prediction');

    expect(
      await screen.findByText('Simulation only — not real Mumbai performance'),
    ).toBeInTheDocument();
    expect(screen.getByText(/SIMULATION ONLY/)).toBeInTheDocument();
    expect(await screen.findByText(/Andheri · scheduled/)).toBeInTheDocument();

    const runButton = screen.getByRole('button', { name: 'Run simulation' });
    await waitFor(() => expect(runButton).toBeEnabled());
    fireEvent.click(runButton);

    expect(await screen.findByText('Simulated estimate')).toBeInTheDocument();
    expect(screen.getAllByText('2.4 min').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/expected arrival/)).toBeInTheDocument();
    expect(screen.getByText('Holdout MAE')).toBeInTheDocument();
    expect(screen.getByText(/not real-world accuracy/i)).toBeInTheDocument();
  });

  it('keeps real prediction disabled and explains when simulation is off', async () => {
    installFetchMock({ simulationAvailable: false });
    render(<App />);
    await screen.findByText('SYNTHETIC SCHEDULED DATA');

    openTab('Prediction');

    expect(await screen.findByText('No real prediction is shown')).toBeInTheDocument();
    expect(
      screen.getAllByText(/No validated actual-running observations are configured/i).length,
    ).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Observed prediction')).toBeInTheDocument();
    expect(screen.getAllByText('UNAVAILABLE').length).toBeGreaterThanOrEqual(1);
  });

  it('labels an observed historical release and explains the retrospective estimate', async () => {
    installObservedFetchMock();
    render(<App />);

    expect(await screen.findByText('THIRD-PARTY OBSERVED (HISTORICAL)')).toBeInTheDocument();
    expect(screen.getByText('1,638 OBSERVED EVENTS')).toBeInTheDocument();
    expect(screen.getByText('HISTORICAL PREDICTION ENABLED')).toBeInTheDocument();
    expect(screen.getAllByText(/not live/i).length).toBeGreaterThanOrEqual(1);

    openTab('Prediction');

    expect(
      await screen.findByText('Retrospective historical estimate — not live'),
    ).toBeInTheDocument();
    const runButton = screen.getByRole('button', { name: 'Estimate historical delay' });
    await waitFor(() => expect(runButton).toBeEnabled());
    fireEvent.click(runButton);

    expect(await screen.findByText('Historical holdout estimate')).toBeInTheDocument();
    expect(screen.getAllByText('2.6 min').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/third-party observed labels/i).length).toBeGreaterThanOrEqual(1);
  });

  it('shows observed delay analytics for the historical holdout', async () => {
    installObservedFetchMock();
    render(<App />);
    await screen.findByText('THIRD-PARTY OBSERVED (HISTORICAL)');

    openTab('Analytics');

    expect(await screen.findByText('Delay analytics')).toBeInTheDocument();
    expect(screen.getByText('OBSERVED')).toBeInTheDocument();
    expect(screen.getByText(/not live or official/i)).toBeInTheDocument();
    expect(screen.getByText('Bandra')).toBeInTheDocument();
    expect(screen.getAllByText('1,638').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Median observed delay by scheduled hour')).toBeInTheDocument();
    expect(screen.getByText('Direction comparison')).toBeInTheDocument();
    expect(screen.getByText('Coverage')).toBeInTheDocument();
    expect(screen.getByText('17.9%')).toBeInTheDocument();
  });

  it('never offers the simulation model for a real scheduled release', async () => {
    installScheduledFetchMock();
    render(<App />);
    await screen.findByText('SCHEDULED DATA');

    openTab('Prediction');

    expect(await screen.findByText('No real prediction is shown')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Run simulation' })).not.toBeInTheDocument();
    expect(
      screen.queryByText('Simulation only — not real Mumbai performance'),
    ).not.toBeInTheDocument();
    expect(
      screen.getAllByText(/No validated actual-running observations/i).length,
    ).toBeGreaterThanOrEqual(1);
  });

  it('lists provenance and limitations', async () => {
    render(<App />);
    await screen.findByText('SYNTHETIC SCHEDULED DATA');

    openTab('Method');

    expect(screen.getByText('Where this data comes from')).toBeInTheDocument();
    expect(screen.getByText(/YATRIQ project \(generated fixture\)/)).toBeInTheDocument();
    expect(screen.getByText('What this build does not do')).toBeInTheDocument();
    expect(screen.getByText(/No live train positions/i)).toBeInTheDocument();
  });

  it('shows a recoverable error when the API is unreachable', async () => {
    installFetchMock({ failures: { '/api/v1/meta': 500 } });
    render(<App />);

    expect(await screen.findByText('Could not load data')).toBeInTheDocument();
    expect(screen.getByText(/The dashboard needs the YATRIQ API/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });
});
