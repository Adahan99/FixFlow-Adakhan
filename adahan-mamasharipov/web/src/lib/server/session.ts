import "server-only";
import type { NextResponse } from "next/server";
import { cookies } from "next/headers";
import type { MembershipOut, SessionInfo, TokenResponse, UserOut } from "@/lib/types";
import { API_URL, COOKIE, cookieOptions } from "./config";

export function backend(path: string, init: RequestInit & { access?: string; org?: string } = {}) {
  const { access, org, headers, ...rest } = init;
  const h = new Headers(headers);
  if (access) h.set("Authorization", `Bearer ${access}`);
  if (org) h.set("X-Organization-Id", org);
  return fetch(`${API_URL}${path}`, { ...rest, headers: h, cache: "no-store" });
}

export function pickMembership(memberships: MembershipOut[], orgId?: string | null): MembershipOut {
  return memberships.find((m) => m.organization_id === orgId) ?? memberships[0];
}

export function setSessionCookies(
  res: NextResponse,
  tokens: { access_token: string; refresh_token: string },
  current?: MembershipOut,
) {
  res.cookies.set(COOKIE.access, tokens.access_token, cookieOptions());
  res.cookies.set(COOKIE.refresh, tokens.refresh_token, cookieOptions());
  if (current) setOrgCookies(res, current);
}

export function setOrgCookies(res: NextResponse, current: MembershipOut) {
  res.cookies.set(COOKIE.org, current.organization_id, cookieOptions());
  res.cookies.set(COOKIE.role, current.role, cookieOptions());
}

export function clearSessionCookies(res: NextResponse) {
  for (const name of Object.values(COOKIE)) res.cookies.set(name, "", { ...cookieOptions(0), maxAge: 0 });
}

export async function refreshTokens(refresh: string): Promise<TokenResponse | null> {
  const res = await backend("/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refresh }),
  });
  return res.ok ? ((await res.json()) as TokenResponse) : null;
}

export type ServerSession =
  | { status: "ok"; session: SessionInfo }
  | { status: "anonymous" }
  | { status: "expired" };

/** Server-component session lookup; the backend is the authority for membership and role. */
export async function getServerSession(): Promise<ServerSession> {
  const jar = await cookies();
  const access = jar.get(COOKIE.access)?.value;
  if (!access) return jar.get(COOKIE.refresh) ? { status: "expired" } : { status: "anonymous" };
  const res = await backend("/me", { access });
  if (res.status === 401) return { status: "expired" };
  if (!res.ok) return { status: "anonymous" };
  const me = (await res.json()) as { user: UserOut; memberships: MembershipOut[] };
  if (me.memberships.length === 0) return { status: "anonymous" };
  const current = pickMembership(me.memberships, jar.get(COOKIE.org)?.value);
  return { status: "ok", session: { user: me.user, memberships: me.memberships, current } };
}
