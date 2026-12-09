import { useEffect, useState } from 'react';

import { fetchJson } from '../api.js';

export function useApi(path, { enabled = true } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: Boolean(path && enabled) });
  const [requestId, setRequestId] = useState(0);

  useEffect(() => {
    if (!path || !enabled) {
      setState({ data: null, error: null, loading: false });
      return undefined;
    }

    const controller = new AbortController();
    setState({ data: null, error: null, loading: true });

    fetchJson(path, { signal: controller.signal })
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((error) => {
        if (error.name === 'AbortError') return;
        setState({ data: null, error, loading: false });
      });

    return () => controller.abort();
  }, [path, enabled, requestId]);

  return {
    ...state,
    reload: () => setRequestId((value) => value + 1),
  };
}
