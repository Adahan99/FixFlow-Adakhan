// @vitest-environment node
import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
vi.mock("next/headers", () => ({
  cookies: async () => ({ get: (name: string) => (name === "ff_access" ? { value: "token" } : undefined) }),
}));

const upstream = vi.fn(async () => new Response(JSON.stringify({ ok: true }), { status: 200, headers: { "content-type": "application/json" } }));
beforeEach(() => {
  upstream.mockClear();
  vi.stubGlobal("fetch", upstream);
});

function post(path: string, headers: Record<string, string>, method = "POST") {
  return new NextRequest(`http://localhost:3000${path}`, {
    method,
    headers: { host: "localhost:3000", "content-type": "application/json", ...headers },
    body: "{}",
  });
}
const ctx = { params: Promise.resolve({ path: ["requests"] }) };

describe("CSRF defence on the API proxy (SEC-03)", () => {
  it("rejects a cross-origin POST with 403 and never calls the API", async () => {
    const { POST } = await import("@/app/api/bff/[...path]/route");
    const res = await POST(post("/api/bff/requests", { origin: "https://evil.example" }), ctx);
    expect(res.status).toBe(403);
    expect((await res.json()).error.code).toBe("CSRF_REJECTED");
    expect(upstream).not.toHaveBeenCalled();
  });

  it("rejects mutating requests that carry no Origin or Referer, and a spoofed 'null' origin", async () => {
    const { POST, DELETE, PATCH } = await import("@/app/api/bff/[...path]/route");
    expect((await POST(post("/api/bff/requests", {}), ctx)).status).toBe(403);
    expect((await DELETE(post("/api/bff/requests/1", { origin: "null" }, "DELETE"), ctx)).status).toBe(403);
    expect((await PATCH(post("/api/bff/requests/1", { referer: "https://evil.example/page" }, "PATCH"), ctx)).status).toBe(403);
    expect(upstream).not.toHaveBeenCalled();
  });

  it("rejects a cross-origin login and organization switch too", async () => {
    const session = await import("@/app/api/session/route");
    const org = await import("@/app/api/session/org/route");
    expect((await session.POST(post("/api/session", { origin: "https://evil.example" }))).status).toBe(403);
    expect((await session.DELETE(post("/api/session", { origin: "https://evil.example" }, "DELETE"))).status).toBe(403);
    expect((await org.POST(post("/api/session/org", { origin: "https://evil.example" }))).status).toBe(403);
    expect(upstream).not.toHaveBeenCalled();
  });

  it("lets a same-origin POST through to the API with the session token", async () => {
    const { POST } = await import("@/app/api/bff/[...path]/route");
    const res = await POST(post("/api/bff/requests", { origin: "http://localhost:3000" }), ctx);
    expect(res.status).toBe(200);
    expect(upstream).toHaveBeenCalledOnce();
    const init = (upstream.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect(new Headers(init.headers).get("authorization")).toBe("Bearer token");
  });

  it("accepts the Referer when Origin is absent, and honours forwarded host/proto behind a proxy", async () => {
    const { POST } = await import("@/app/api/bff/[...path]/route");
    expect((await POST(post("/api/bff/requests", { referer: "http://localhost:3000/customer/new" }), ctx)).status).toBe(200);
    const behindProxy = post("/api/bff/requests", { origin: "https://fixflow.example", "x-forwarded-host": "fixflow.example", "x-forwarded-proto": "https" });
    expect((await POST(behindProxy, ctx)).status).toBe(200);
  });

  it("does not interfere with safe methods", async () => {
    const { GET } = await import("@/app/api/bff/[...path]/route");
    const res = await GET(new NextRequest("http://localhost:3000/api/bff/requests", { headers: { host: "localhost:3000" } }), ctx);
    expect(res.status).toBe(200);
  });
});
