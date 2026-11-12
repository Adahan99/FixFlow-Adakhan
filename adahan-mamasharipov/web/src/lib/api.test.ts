import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest } from "@/lib/api";

function jsonResponse(body: unknown, status: number, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

describe("apiRequest", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it("sends the bearer token and explicit organization header", async () => {
    localStorage.setItem("token", "tok-1");
    localStorage.setItem("org_id", "org-1");
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ ok: true }, 200));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest<{ ok: boolean }>("/requests")).resolves.toEqual({ ok: true });

    const headers = fetchMock.mock.calls[0][1].headers as Record<string, string>;
    expect(headers["Authorization"]).toBe("Bearer tok-1");
    expect(headers["X-Organization-ID"]).toBe("org-1");
  });

  it("turns the unified error envelope into an ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(
          { error: { code: "SCHEDULE_CONFLICT", message: "Slot taken", details: { a: 1 } }, request_id: "rid-9" },
          409,
        ),
      ),
    );

    const err = await apiRequest("/assignments", { method: "POST" }).catch((e: unknown) => e);

    expect(err).toBeInstanceOf(ApiError);
    const apiErr = err as ApiError;
    expect(apiErr.status).toBe(409);
    expect(apiErr.code).toBe("SCHEDULE_CONFLICT");
    expect(apiErr.message).toBe("Slot taken");
    expect(apiErr.requestId).toBe("rid-9");
    expect(apiErr.details).toEqual({ a: 1 });
  });

  it("never reports success for a failed response, even with a non-JSON body", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("<html>bad gateway</html>", { status: 502 })),
    );
    const err = (await apiRequest("/requests").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(502);
    expect(err.message).toContain("502");
  });
});
