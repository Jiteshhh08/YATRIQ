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
  const healthUrl = `${appConfig.mlServiceUrl}/health`;
  const readyUrl = `${appConfig.mlServiceUrl}/ready`;
  const results = await Promise.allSettled([
    requestJson(healthUrl, { timeoutMs: appConfig.mlTimeoutMs }),
    requestJson(readyUrl, { timeoutMs: appConfig.mlTimeoutMs }),
  ]);

  const [healthResult, readyResult] = results;
  const health = healthResult.status === 'fulfilled' ? healthResult.value : null;
  const ready = readyResult.status === 'fulfilled' ? readyResult.value : null;

  return {
    reachable: Boolean(health?.ok),
    health: health?.body || null,
    ready: ready?.body || null,
    error:
      healthResult.status === 'rejected'
        ? errorMessage(healthResult.reason)
        : health?.ok
          ? null
          : `ML service health check returned HTTP ${health?.status ?? 'unknown'}.`,
  };
}
