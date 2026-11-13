import type { MembershipOut } from "@/lib/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

/** Header that selects the active organization on every protected request (ROLE-02, AUTH-03). */
const ORG_HEADER = "X-Organization-Id";

const TOKEN_KEY = "token";
const ORG_KEY = "org_id";
const ROLE_KEY = "role";
const TZ_KEY = "org_timezone";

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

async function parseApiError(response: Response): Promise<ApiError> {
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

function stored(key: string): string | null {
  return typeof window !== "undefined" ? localStorage.getItem(key) : null;
}

export async function apiRequest<T>(
  endpoint: string,
  options: RequestInit = {},
  orgId?: string,
): Promise<T> {
  const token = stored(TOKEN_KEY);
  const activeOrg = orgId || stored(ORG_KEY);

  const headers: Record<string, string> = { ...(options.headers as Record<string, string>) };
  // Multipart bodies need the browser-generated boundary, so only JSON gets an explicit type.
  if (!(options.body instanceof FormData)) headers["Content-Type"] = "application/json";
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (activeOrg) headers[ORG_HEADER] = activeOrg;

  const response = await fetch(`${API_BASE}${endpoint}`, { ...options, headers });
  if (!response.ok) throw await parseApiError(response);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

/** Persists the token and the explicitly chosen organization membership. */
export function saveSession(accessToken: string, membership: MembershipOut): void {
  localStorage.setItem(TOKEN_KEY, accessToken);
  localStorage.setItem(ORG_KEY, membership.organization_id);
  localStorage.setItem(ROLE_KEY, membership.role);
  localStorage.setItem(TZ_KEY, membership.timezone);
}

/** IANA timezone of the active organization (DATA-03); falls back to the demo default. */
export function orgTimezone(): string {
  return stored(TZ_KEY) ?? "Asia/Bishkek";
}
