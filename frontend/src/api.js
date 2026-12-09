export class ApiError extends Error {
  constructor(message, { status, code } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

export async function fetchJson(path, { signal } = {}) {
  const response = await fetch(path, {
    signal,
    headers: { accept: 'application/json' },
  });

  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  if (!response.ok) {
    throw new ApiError(body?.error?.message || `Request failed with HTTP ${response.status}.`, {
      status: response.status,
      code: body?.error?.code,
    });
  }

  return body;
}
