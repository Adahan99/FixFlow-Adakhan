import { NextResponse, type NextRequest } from "next/server";
import { cookies } from "next/headers";
import type { TokenResponse } from "@/lib/types";
import { COOKIE } from "@/lib/server/config";
import { rejectCrossOrigin } from "@/lib/server/csrf";
import {
  backend,
  clearSessionCookies,
  getServerSession,
  pickMembership,
  setSessionCookies,
} from "@/lib/server/session";

export const dynamic = "force-dynamic";

/** Current session for the browser (no tokens). */
export async function GET() {
  const result = await getServerSession();
  if (result.status !== "ok") {
    return NextResponse.json(
      {
        error: {
          code: result.status === "expired" ? "SESSION_EXPIRED" : "UNAUTHENTICATED",
          message: "Session expired",
        },
      },
      { status: 401 },
    );
  }
  return NextResponse.json(result.session);
}

/** Login: the Next server exchanges credentials for tokens and keeps them in httpOnly cookies. */
export async function POST(req: NextRequest) {
  const rejected = rejectCrossOrigin(req);
  if (rejected) return rejected;
  const body = await req.text();
  const res = await backend("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
  });
  const text = await res.text();
  if (!res.ok) {
    return new NextResponse(text, { status: res.status, headers: { "Content-Type": "application/json" } });
  }
  const tokens = JSON.parse(text) as TokenResponse;
  if (tokens.memberships.length === 0) {
    return NextResponse.json(
      { error: { code: "NO_MEMBERSHIP", message: "This account has no active organization" } },
      { status: 403 },
    );
  }
  const jar = await cookies();
  const current = pickMembership(tokens.memberships, jar.get(COOKIE.org)?.value);
  const out = NextResponse.json({ user: tokens.user, memberships: tokens.memberships, current });
  setSessionCookies(out, tokens, current);
  return out;
}

export async function DELETE(req: NextRequest) {
  const rejected = rejectCrossOrigin(req);
  if (rejected) return rejected;
  const jar = await cookies();
  const access = jar.get(COOKIE.access)?.value;
  const refresh = jar.get(COOKIE.refresh)?.value;
  if (access && refresh) {
    await backend("/auth/logout", {
      method: "POST",
      access,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    }).catch(() => undefined);
  }
  const out = new NextResponse(null, { status: 204 });
  clearSessionCookies(out);
  return out;
}
