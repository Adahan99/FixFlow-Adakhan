import "server-only";
import { cache } from "react";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import type { Role, SessionInfo } from "@/lib/types";
import { getServerSession } from "./session";

const session = cache(getServerSession);

/**
 * Authoritative server-side protection: the role comes from the API, not from a cookie.
 * No session -> /login; expired access token -> refresh then return; wrong role -> /forbidden.
 */
export async function requireSession(roles?: Role[]): Promise<SessionInfo> {
  const result = await session();
  const path = (await headers()).get("x-next-path") ?? "/";
  if (result.status === "expired") redirect(`/api/session/refresh?next=${encodeURIComponent(path)}`);
  if (result.status !== "ok") redirect(`/login?next=${encodeURIComponent(path)}`);
  if (roles && !roles.includes(result.session.current.role)) redirect("/forbidden");
  return result.session;
}
