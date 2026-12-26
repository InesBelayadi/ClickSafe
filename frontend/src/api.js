import { getToken } from "./session.js";

// The only place that knows where the API lives. In development the site runs on port 3000.
const API_BASE = import.meta.env.DEV ? "http://localhost:8000" : location.origin;

export class ApiError extends Error {
  constructor(message, status, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** Call the API. Every failure becomes an ApiError with a message fit to show. */
export async function api(path, { method = "GET", body, auth = true } = {}) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (auth) headers.Authorization = `Bearer ${await getToken()}`;
  let response;
  try {
    response = await fetch(API_BASE + path, { method, headers, body: body && JSON.stringify(body) });
  } catch {
    throw new ApiError("Cannot reach the ClickSafe server. Check that it is running, then try again.", 0);
  }
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  const detail = Array.isArray(data.detail)
    ? "Some of the text is too long or not valid. Shorten it and try again."
    : data.detail;
  throw new ApiError(detail || `The server returned an error (${response.status}).`, response.status, data.code);
}

export const post = (path, body) => api(path, { method: "POST", body });
