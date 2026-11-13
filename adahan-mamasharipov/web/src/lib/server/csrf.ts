import "server-only";
import { NextResponse, type NextRequest } from "next/server";

const SAFE = new Set(["GET", "HEAD", "OPTIONS"]);

/** The origin the browser used to reach this server (honours reverse-proxy headers). */
function ownOrigin(req: NextRequest): string {
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host") ?? req.nextUrl.host;
  const proto = req.headers.get("x-forwarded-proto")?.split(",")[0] ?? req.nextUrl.protocol.replace(":", "");
  return `${proto}://${host}`;
}

function allowedOrigins(req: NextRequest): Set<string> {
  const extra = (process.env.WEB_ALLOWED_ORIGINS ?? "").split(",").map((o) => o.trim()).filter(Boolean);
  return new Set([ownOrigin(req), ...extra]);
}

/**
 * CSRF defence for cookie-authenticated requests (SEC-03). Besides SameSite=Lax on the session
 * cookies, every state-changing request must come from this site: the browser-set `Origin` header
 * (or, if absent, the `Referer` origin) has to match. A request with neither is rejected, because
 * browsers always send one of them on cross-site form posts and fetches.
 * Returns a 403 response to send, or null when the request may proceed.
 */
export function rejectCrossOrigin(req: NextRequest): NextResponse | null {
  if (SAFE.has(req.method)) return null;
  const origin = req.headers.get("origin");
  let claimed: string | null = origin && origin !== "null" ? origin : null;
  if (!claimed && !origin) {
    const referer = req.headers.get("referer");
    try {
      claimed = referer ? new URL(referer).origin : null;
    } catch {
      claimed = null;
    }
  }
  if (claimed && allowedOrigins(req).has(claimed)) return null;
  return NextResponse.json(
    { error: { code: "CSRF_REJECTED", message: "Cross-site request rejected" } },
    { status: 403 },
  );
}
