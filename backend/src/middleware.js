import { ApiError } from './errors.js';

export function securityHeaders(_request, response, next) {
  response.setHeader('X-Content-Type-Options', 'nosniff');
  response.setHeader('X-Frame-Options', 'DENY');
  response.setHeader('Referrer-Policy', 'no-referrer');
  response.setHeader('Cache-Control', 'no-store');
  next();
}

export function cors(appConfig) {
  return (request, response, next) => {
    if (!appConfig.corsOrigin) {
      next();
      return;
    }

    const origin = request.get('origin');
    if (origin && origin === appConfig.corsOrigin) {
      response.setHeader('Access-Control-Allow-Origin', origin);
      response.setHeader('Vary', 'Origin');
      response.setHeader('Access-Control-Allow-Methods', 'GET,POST,OPTIONS');
      response.setHeader('Access-Control-Allow-Headers', 'content-type');
    }

    if (request.method === 'OPTIONS') {
      response.status(204).end();
      return;
    }

    next();
  };
}

export function rateLimit(rateConfig, logger = console) {
  const hits = new Map();
  const { windowMs, max, disabled } = rateConfig;

  if (disabled) {
    return (_request, _response, next) => next();
  }

  return (request, response, next) => {
    const now = Date.now();
    const key = request.ip || 'unknown';
    const current = hits.get(key);

    if (!current || current.resetAt <= now) {
      hits.set(key, { count: 1, resetAt: now + windowMs });
    } else {
      current.count += 1;
      if (current.count > max) {
        const retryAfter = Math.ceil((current.resetAt - now) / 1000);
        response.setHeader('Retry-After', String(retryAfter));
        next(new ApiError(429, 'RATE_LIMITED', 'Too many requests. Retry later.'));
        return;
      }
    }

    if (hits.size > 5_000) {
      for (const [address, entry] of hits) {
        if (entry.resetAt <= now) hits.delete(address);
      }
      if (hits.size > 5_000) {
        logger.warn('Rate-limit table exceeded 5000 entries; clearing.');
        hits.clear();
      }
    }

    next();
  };
}

export function notFound(request, _response, next) {
  next(new ApiError(404, 'NOT_FOUND', `No route matches ${request.method} ${request.path}.`));
}

export function errorHandler(logger = console) {
  // Express identifies error middleware by arity; all four arguments are required.
  return (error, request, response, _next) => {
    let resolved = error;

    if (error?.type === 'entity.parse.failed') {
      resolved = new ApiError(400, 'INVALID_JSON', 'Request body is not valid JSON.');
    } else if (error?.type === 'entity.too.large') {
      resolved = new ApiError(413, 'PAYLOAD_TOO_LARGE', 'Request body exceeds the size limit.');
    } else if (!(error instanceof ApiError)) {
      resolved = new ApiError(500, 'INTERNAL_ERROR', 'Unexpected server error.');
    }

    if (resolved.status >= 500) {
      logger.error(`${request.method} ${request.originalUrl} -> ${resolved.status} ${resolved.code}`, error);
    }

    response.status(resolved.status).json(resolved.toResponse());
  };
}
