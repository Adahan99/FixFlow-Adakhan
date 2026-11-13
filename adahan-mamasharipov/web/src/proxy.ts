import { NextResponse, type NextRequest } from "next/server";

const HOME: Record<string, string> = { CUSTOMER: "/customer", DISPATCHER: "/dispatcher", ORG_ADMIN: "/dispatcher" };
const PUBLIC_PREFIXES = ["/login", "/forbidden", "/_next", "/favicon"];

/**
 * Cheap first gate (Next 16 proxy.ts): no session cookie goes to /login with a return URL, a
 * wrong area for the cached role goes to /forbidden. The authoritative check (role from the API)
 * runs in the area layouts, so a forged cookie never grants data access.
 */
export function proxy(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  if (PUBLIC_PREFIXES.some((p) => pathname.startsWith(p))) return NextResponse.next();

  const hasSession = req.cookies.has("ff_access") || req.cookies.has("ff_refresh");
  if (!hasSession) {
    const login = new URL("/login", req.url);
    if (pathname !== "/") login.searchParams.set("next", pathname + search);
    return NextResponse.redirect(login);
  }
  const role = req.cookies.get("ff_role")?.value ?? "";
  if (pathname === "/") return NextResponse.redirect(new URL(HOME[role] ?? "/forbidden", req.url));
  const area = pathname.split("/")[1];
  const allowed =
    (area === "customer" && role === "CUSTOMER") ||
    (area === "dispatcher" && (role === "DISPATCHER" || role === "ORG_ADMIN")) ||
    (area === "admin" && role === "ORG_ADMIN");
  if (["customer", "dispatcher", "admin"].includes(area) && role && !allowed) {
    return NextResponse.redirect(new URL("/forbidden", req.url));
  }
  // Server layouts need the current path to build a "return to" URL after a token refresh.
  const headers = new Headers(req.headers);
  headers.set("x-next-path", pathname + search);
  return NextResponse.next({ request: { headers } });
}

export const config = { matcher: ["/((?!api/|_next/static|_next/image|favicon.ico).*)"] };
