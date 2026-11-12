const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

/** Error raised for every non-2xx API response; mirrors the backend error envelope (API-01). */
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

export async function parseApiError(response: Response): Promise<ApiError> {
  let body: ErrorEnvelope = {};
  try {
    body = (await response.json()) as ErrorEnvelope;
  } catch {
    // Non-JSON error body (e.g. proxy error page): fall through to generic message.
  }
  return new ApiError(
    response.status,
    body.error?.code ?? "HTTP_ERROR",
    body.error?.message ?? `Request failed with status ${response.status}`,
    body.error?.details ?? null,
    body.request_id ?? response.headers.get("X-Request-ID"),
  );
}

export async function apiRequest<T>(
  endpoint: string,
  options: RequestInit = {},
  orgId?: string,
): Promise<T> {
  const token = typeof window !== "undefined" ? localStorage.getItem("token") : null;
  const activeOrg = orgId || (typeof window !== "undefined" ? localStorage.getItem("org_id") : null);

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (activeOrg) headers["X-Organization-ID"] = activeOrg;

  const response = await fetch(`${API_BASE}${endpoint}`, { ...options, headers });
  if (!response.ok) throw await parseApiError(response);
  return response.json() as Promise<T>;
}
