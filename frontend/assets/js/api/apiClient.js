/**
 * apiClient.js
 * Single fetch wrapper. Parses the backend's error envelope:
 *   { "error": { "code": "...", "message": "...", "details": {} } }
 * Every API module imports apiFetch — no fetch() calls anywhere else.
 */

export class ApiError extends Error {
  constructor(code, message, details = {}, status = 0) {
    super(message);
    this.name    = "ApiError";
    this.code    = code;
    this.details = details;
    this.status  = status;
  }
}

export async function apiFetch(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (err) {
    throw new ApiError("network_error", "Cannot reach the backend server.", { reason: err.message });
  }

  let body = null;
  try { body = await response.json(); } catch { /* no body */ }

  if (!response.ok) {
    const e = body?.error ?? { code: "unknown", message: `HTTP ${response.status}`, details: {} };
    throw new ApiError(e.code, e.message, e.details, response.status);
  }
  return body;
}
