import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, describeError, fieldErrors, setActiveOrg, setSessionExpiredHandler, withQuery } from "@/lib/api";

function json(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

afterEach(() => {
  setActiveOrg(null);
  setSessionExpiredHandler(null);
  vi.unstubAllGlobals();
});

describe("api client", () => {
  it("goes through the same-origin proxy and sends the active organization", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    setActiveOrg("org-1");
    await api("/requests", { query: { page: 2, q: "", status: undefined, sla: "OVERDUE" } });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/bff/requests?page=2&sla=OVERDUE"); // empty/undefined filters are dropped
    expect(init.headers["X-Organization-Id"]).toBe("org-1");
    expect(init.headers.Authorization).toBeUndefined(); // tokens never reach page code
  });

  it("sends JSON bodies as POST and FormData without a forced content type", async () => {
    const fetchMock = vi.fn().mockImplementation(async () => json({ id: "x" }, 201));
    vi.stubGlobal("fetch", fetchMock);
    await api("/requests", { body: { title: "t" } });
    expect(fetchMock.mock.calls[0][1].method).toBe("POST");
    expect(fetchMock.mock.calls[0][1].headers["Content-Type"]).toBe("application/json");
    await api("/requests/1/files", { body: new FormData() });
    expect(fetchMock.mock.calls[1][1].headers["Content-Type"]).toBeUndefined();
  });

  it("turns the error envelope into an ApiError with request id", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(json({ error: { code: "INVALID_TRANSITION", message: "Nope", details: [] }, request_id: "r-1" }, 409)),
    );
    const error = await api("/x").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, code: "INVALID_TRANSITION", requestId: "r-1" });
    expect(describeError(error)).toBe("Nope");
  });

  it("calls the session-expired handler on 401", async () => {
    const handler = vi.fn();
    setSessionExpiredHandler(handler);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ error: { code: "SESSION_EXPIRED", message: "Expired" } }, 401)));
    await expect(api("/me")).rejects.toBeInstanceOf(ApiError);
    expect(handler).toHaveBeenCalledOnce();
  });

  it("survives a non-JSON gateway error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>bad gateway</html>", { status: 502 })));
    const error = (await api("/x").catch((e) => e)) as ApiError;
    expect(error.status).toBe(502);
    expect(error.code).toBe("HTTP_ERROR");
  });

  it("maps server validation details to form field names", () => {
    const error = new ApiError(422, "VALIDATION_ERROR", "bad", [
      { field: "body.title", message: "too short" },
      { field: "body.title", message: "second message is ignored" },
      { field: "query.page", message: "must be positive" },
    ], null);
    expect(fieldErrors(error)).toEqual({ title: "too short", page: "must be positive" });
    expect(fieldErrors(new Error("x"))).toEqual({});
  });

  it("describes a network failure in plain words", () => {
    expect(describeError(new TypeError("Failed to fetch"))).toMatch(/cannot be reached/i);
  });

  it("builds query strings", () => {
    expect(withQuery("/a")).toBe("/a");
    expect(withQuery("/a", { b: true, c: 0 })).toBe("/a?b=true&c=0");
  });
});
