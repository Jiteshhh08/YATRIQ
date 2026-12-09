import { badRequest } from '../errors.js';

const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

export function parseDirection(value) {
  if (value === undefined) return undefined;
  if (value !== 'up' && value !== 'down') {
    throw badRequest("Query parameter 'direction' must be 'up' or 'down'.", { direction: value });
  }
  return value;
}

export function parseServiceDate(value) {
  if (value === undefined) return undefined;
  if (!DATE_PATTERN.test(value)) {
    throw badRequest("Query parameter 'serviceDate' must use YYYY-MM-DD.", { serviceDate: value });
  }
  const parsed = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) {
    throw badRequest("Query parameter 'serviceDate' is not a real calendar date.", { serviceDate: value });
  }
  return value;
}

export function parseInteger(value, name, { fallback, min = 0, max = Number.MAX_SAFE_INTEGER }) {
  if (value === undefined) return fallback;
  if (!/^\d+$/.test(String(value))) {
    throw badRequest(`Query parameter '${name}' must be a non-negative integer.`);
  }
  const parsed = Number(value);
  if (!Number.isSafeInteger(parsed) || parsed < min || parsed > max) {
    throw badRequest(`Query parameter '${name}' must be between ${min} and ${max}.`);
  }
  return parsed;
}

export function requireString(value, name, { maxLength = 200 } = {}) {
  if (typeof value !== 'string' || value.trim().length === 0) {
    throw badRequest(`Field '${name}' must be a non-empty string.`);
  }
  if (value.length > maxLength) {
    throw badRequest(`Field '${name}' must be at most ${maxLength} characters.`);
  }
  return value.trim();
}

export function requireDate(value, name) {
  if (typeof value !== 'string' || !DATE_PATTERN.test(value) || parseServiceDate(value) !== value) {
    throw badRequest(`Field '${name}' must be a real date in YYYY-MM-DD format.`);
  }
  return value;
}
