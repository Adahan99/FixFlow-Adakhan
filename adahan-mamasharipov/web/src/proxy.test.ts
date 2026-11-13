// @vitest-environment node
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { proxy } from "@/proxy";

function request(path: string, cookies: Record<string, string> = {}) {
  const headers = new Headers();
  const cookie = Object.entries(cookies)
    .map(([k, v]) => `${k}=${v}`)
    .join("; ");
  if (cookie) headers.set("cookie", cookie);
  return new NextRequest(`http://localhost:3000${path}`, { headers });
}
const location = (res: Response) => (res.headers.get("location") ? new URL(res.headers.get("location")!).pathname + new URL(res.headers.get("location")!).search : null);

describe("protected routes (proxy.ts)", () => {
  it("sends anonymous visitors to /login with a return URL", () => {
    const res = proxy(request("/dispatcher/requests?status=SCHEDULED"));
    expect(res.status).toBe(307);
    expect(location(res)).toBe("/login?next=%2Fdispatcher%2Frequests%3Fstatus%3DSCHEDULED");
    expect(location(proxy(request("/")))).toBe("/login");
  });

  it("lets the login and forbidden pages through without a session", () => {
    expect(proxy(request("/login")).headers.get("location")).toBeNull();
    expect(proxy(request("/forbidden")).headers.get("location")).toBeNull();
  });

  it("sends a signed-in user to the home of their role", () => {
    expect(location(proxy(request("/", { ff_access: "t", ff_role: "CUSTOMER" })))).toBe("/customer");
    expect(location(proxy(request("/", { ff_access: "t", ff_role: "DISPATCHER" })))).toBe("/dispatcher");
    expect(location(proxy(request("/", { ff_access: "t", ff_role: "ORG_ADMIN" })))).toBe("/dispatcher");
  });

  it("answers 403 (forbidden page) for the wrong role", () => {
    expect(location(proxy(request("/admin/audit", { ff_access: "t", ff_role: "DISPATCHER" })))).toBe("/forbidden");
    expect(location(proxy(request("/dispatcher", { ff_access: "t", ff_role: "CUSTOMER" })))).toBe("/forbidden");
    expect(location(proxy(request("/customer/new", { ff_access: "t", ff_role: "ORG_ADMIN" })))).toBe("/forbidden");
    expect(location(proxy(request("/dispatcher", { ff_access: "t", ff_role: "TECHNICIAN" })))).toBe("/forbidden");
  });

  it("passes the right role through and exposes the current path to layouts", () => {
    const res = proxy(request("/admin/audit?page=2", { ff_access: "t", ff_role: "ORG_ADMIN" }));
    expect(res.headers.get("location")).toBeNull();
    expect(res.headers.get("x-middleware-request-x-next-path")).toBe("/admin/audit?page=2");
  });

  it("treats a refresh-token-only session as signed in (the layout refreshes it)", () => {
    expect(proxy(request("/customer", { ff_refresh: "r", ff_role: "CUSTOMER" })).headers.get("location")).toBeNull();
  });
});
