async function requestJson(url, { method = 'GET', body, timeoutMs } = {}) {
  const response = await fetch(url, {
    method,
    headers: body === undefined ? undefined : { 'content-type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(timeoutMs),
  });

  const text = await response.text();
  let parsed = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { raw: text.slice(0, 200) };
    }
  }

  return { ok: response.ok, status: response.status, body: parsed };
}

function errorMessage(reason) {
  if (reason?.name === 'TimeoutError') return 'ML service did not respond in time.';
  return reason?.message || 'ML service is unreachable.';
}

export async function fetchMlHealth(appConfig) {
  const baseUrl = appConfig.mlServiceUrl;
  const results = await Promise.allSettled([
    requestJson(`${baseUrl}/health`, { timeoutMs: appConfig.mlTimeoutMs }),
    requestJson(`${baseUrl}/ready`, { timeoutMs: appConfig.mlTimeoutMs }),
    requestJson(`${baseUrl}/simulation`, { timeoutMs: appConfig.mlTimeoutMs }),
    requestJson(`${baseUrl}/observed`, { timeoutMs: appConfig.mlTimeoutMs }),
  ]);

  const [healthResult, readyResult, simulationResult, observedResult] = results;
  const health = healthResult.status === 'fulfilled' ? healthResult.value : null;
  const ready = readyResult.status === 'fulfilled' ? readyResult.value : null;
  const simulation = simulationResult.status === 'fulfilled' ? simulationResult.value : null;
  const observed = observedResult.status === 'fulfilled' ? observedResult.value : null;

  return {
    reachable: Boolean(health?.ok),
    health: health?.body || null,
    ready: ready?.body || null,
    simulation: simulation?.ok ? simulation.body : null,
    observed: observed?.ok ? observed.body : null,
    error:
      healthResult.status === 'rejected'
        ? errorMessage(healthResult.reason)
        : health?.ok
          ? null
          : `ML service health check returned HTTP ${health?.status ?? 'unknown'}.`,
  };
}

export async function requestPrediction(appConfig, payload) {
  return requestJson(`${appConfig.mlServiceUrl}/predict`, {
    method: 'POST',
    body: payload,
    timeoutMs: appConfig.mlTimeoutMs,
  });
}
