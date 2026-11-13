// The one API client. Every call goes through the same-origin BFF proxy (/api/bff/*), which
// attaches the bearer token from an httpOnly cookie; the page only tells it which organization.

const BASE = "/api/bff";
const ORG_HEADER = "X-Organization-Id";

let activeOrg: string | null = null;
let onSessionExpired: (() => void) | null = null;

export function setActiveOrg(orgId: string | null): void {
  activeOrg = orgId;
}
export function setSessionExpiredHandler(handler: (() => void) | null): void {
  onSessionExpired = handler;
}

/** Error raised for every non-2xx response; mirrors the backend envelope (API-01). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly requestId: string | null;

  constructor(status: number, code: string, message: string, details: unknown, requestId: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

interface ErrorEnvelope {
  error?: { code?: string; message?: string; details?: unknown };
  request_id?: string;
}

async function parseApiError(response: Response): Promise<ApiError> {
  let body: ErrorEnvelope = {};
  try {
    body = (await response.json()) as ErrorEnvelope;
  } catch {
    // Non-JSON error body (e.g. a proxy error page): generic message below.
  }
  return new ApiError(
    response.status,
    body.error?.code ?? "HTTP_ERROR",
    body.error?.message ?? `Request failed with status ${response.status}`,
    body.error?.details ?? null,
    body.request_id ?? response.headers.get("X-Request-ID"),
  );
}

export type Query = Record<string, string | number | boolean | null | undefined>;

export function withQuery(path: string, query?: Query): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
}

interface Options {
  method?: string;
  query?: Query;
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const headers: Record<string, string> = { ...options.headers };
  const isForm = typeof FormData !== "undefined" && options.body instanceof FormData;
  if (options.body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (activeOrg) headers[ORG_HEADER] = activeOrg;

  const response = await fetch(`${BASE}${withQuery(path, options.query)}`, {
    method: options.method ?? (options.body !== undefined ? "POST" : "GET"),
    headers,
    body:
      options.body === undefined ? undefined : isForm ? (options.body as FormData) : JSON.stringify(options.body),
    signal: options.signal,
    credentials: "same-origin",
  });
  if (!response.ok) {
    const error = await parseApiError(response);
    if (error.status === 401 && onSessionExpired) onSessionExpired();
    throw error;
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Server field errors (`body.title`) mapped to form field names (`title`). */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || !Array.isArray(error.details)) return {};
  const out: Record<string, string> = {};
  for (const item of error.details as { field?: string; message?: string }[]) {
    if (!item.field || !item.message) continue;
    const name = item.field.replace(/^(body|query|path)\./, "");
    out[name] ??= item.message;
  }
  return out;
}

/** Message shown to a person: never a raw stack, always something actionable. */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof TypeError) return "The server cannot be reached. Check your connection and retry.";
  return "Something went wrong. Please retry.";
}
