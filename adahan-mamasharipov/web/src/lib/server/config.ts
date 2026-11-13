import "server-only";

/** Backend base URL as seen from the Next server (compose: http://backend:8000/api/v1). */
export const API_URL =
  process.env.API_INTERNAL_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export const COOKIE = { access: "ff_access", refresh: "ff_refresh", org: "ff_org", role: "ff_role" } as const;

const WEEK = 60 * 60 * 24 * 7;

/** httpOnly cookies: tokens are never readable by page scripts. */
export function cookieOptions(maxAge = WEEK) {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.COOKIE_SECURE === "true",
    path: "/",
    maxAge,
  };
}
