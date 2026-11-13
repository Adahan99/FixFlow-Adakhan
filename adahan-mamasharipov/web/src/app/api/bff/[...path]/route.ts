import { NextResponse, type NextRequest } from "next/server";
import { cookies } from "next/headers";
import { COOKIE } from "@/lib/server/config";
import { rejectCrossOrigin } from "@/lib/server/csrf";
import { backend, clearSessionCookies, refreshTokens, setSessionCookies } from "@/lib/server/session";

export const dynamic = "force-dynamic";

const FORWARD_REQUEST = ["content-type", "accept", "idempotency-key", "last-event-id"];
const FORWARD_RESPONSE = ["content-type", "content-disposition", "cache-control", "x-request-id", "etag"];

/**
 * Same-origin proxy to the API: attaches the bearer token from the httpOnly cookie, refreshes it
 * once on 401 and forwards the active organization (explicit header from the page, else cookie).
 */
async function handle(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const rejected = rejectCrossOrigin(req); // SEC-03: before any cookie is read or the API is called
  if (rejected) return rejected;
  const { path } = await ctx.params;
  const jar = await cookies();
  let access = jar.get(COOKIE.access)?.value;
  const refresh = jar.get(COOKIE.refresh)?.value;
  const org = req.headers.get("x-organization-id") ?? jar.get(COOKIE.org)?.value;
  const target = `/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;
  const hasBody = req.method !== "GET" && req.method !== "HEAD";
  const payload = hasBody ? await req.arrayBuffer() : undefined;
  const headers: Record<string, string> = {};
  for (const name of FORWARD_REQUEST) {
    const value = req.headers.get(name);
    if (value) headers[name] = value;
  }

  const call = () =>
    backend(target, { method: req.method, headers, body: payload, access, org, signal: req.signal });

  let res = access ? await call() : new Response(null, { status: 401 });
  let renewed: { access_token: string; refresh_token: string } | null = null;
  if (res.status === 401 && refresh) {
    renewed = await refreshTokens(refresh);
    if (renewed) {
      access = renewed.access_token;
      res = await call();
    }
  }
  if (res.status === 401 && !renewed) {
    const out = NextResponse.json(
      { error: { code: "SESSION_EXPIRED", message: "Your session has expired" } },
      { status: 401 },
    );
    clearSessionCookies(out);
    return out;
  }

  const out = new NextResponse(res.status === 204 ? null : res.body, { status: res.status });
  for (const name of FORWARD_RESPONSE) {
    const value = res.headers.get(name);
    if (value) out.headers.set(name, value);
  }
  if (res.headers.get("content-type")?.includes("text/event-stream")) {
    out.headers.set("Cache-Control", "no-cache, no-transform");
    out.headers.set("X-Accel-Buffering", "no");
  }
  if (renewed) setSessionCookies(out, renewed);
  return out;
}

export { handle as GET, handle as POST, handle as PUT, handle as PATCH, handle as DELETE };
