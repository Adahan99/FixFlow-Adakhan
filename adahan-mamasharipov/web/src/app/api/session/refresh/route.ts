import { NextResponse, type NextRequest } from "next/server";
import { cookies } from "next/headers";
import { COOKIE } from "@/lib/server/config";
import { clearSessionCookies, refreshTokens, setSessionCookies } from "@/lib/server/session";

/** Landing point for server components that found an expired access token. */
export async function GET(req: NextRequest) {
  const next = req.nextUrl.searchParams.get("next") ?? "/";
  const safeNext = next.startsWith("/") && !next.startsWith("//") ? next : "/";
  const jar = await cookies();
  const refresh = jar.get(COOKIE.refresh)?.value;
  const tokens = refresh ? await refreshTokens(refresh) : null;
  if (!tokens) {
    const login = new URL("/login", req.url);
    login.searchParams.set("expired", "1");
    login.searchParams.set("next", safeNext);
    const out = NextResponse.redirect(login);
    clearSessionCookies(out);
    return out;
  }
  const out = NextResponse.redirect(new URL(safeNext, req.url));
  setSessionCookies(out, tokens);
  return out;
}
