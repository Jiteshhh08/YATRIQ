export class ApiError extends Error {
  constructor(status, code, message, options = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = options.details;
    this.expose = options.expose ?? status < 500;
  }

  toResponse() {
    const error = { code: this.code, message: this.message };
    if (this.details !== undefined) {
      error.details = this.details;
    }
    return { error };
  }
}

export function badRequest(message, details) {
  return new ApiError(400, 'INVALID_REQUEST', message, { details });
}

export function notFound(message) {
  return new ApiError(404, 'NOT_FOUND', message);
}
