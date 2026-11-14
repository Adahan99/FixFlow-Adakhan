import { afterEach, describe, expect, it, vi } from "vitest";
import { connectLive, parseBlock, staleKeys, type LiveEvent } from "@/lib/live";

describe("which queries an event makes stale", () => {
  it("request events hit the lists, the one request, reports and the schedule", () => {
    const keys = staleKeys({ entity: "service_requests", request_id: "r1" });
    expect(keys).toEqual(expect.arrayContaining([["requests"], ["request", "r1"], ["reports"], ["schedule"]]));
  });
  it("assignments hit the schedule, requests and the one request", () => {
    expect(staleKeys({ entity: "assignments", request_id: "r1" })).toEqual(
      expect.arrayContaining([["schedule"], ["requests"], ["request", "r1"]]),
    );
  });
  it("notes and files only touch their own request; notifications only the bell", () => {
    expect(staleKeys({ entity: "work_notes", request_id: "r1" })).toEqual([["request", "r1"]]);
    expect(staleKeys({ entity: "notifications", request_id: null })).toEqual([["notifications"]]);
  });
  it("unknown entities fall back to refetching everything", () => {
    expect(staleKeys({ entity: "something_new", request_id: null })).toBeNull();
  });
});

describe("SSE parsing", () => {
  it("reads event name and data, ignoring heartbeat comments", () => {
    expect(parseBlock('event: change\ndata: {"entity":"assignments"}')).toEqual({ event: "change", data: '{"entity":"assignments"}' });
    expect(parseBlock(": ping")).toBeNull();
  });
});

function sse(chunks: string[], keepOpen = false) {
  const encoder = new TextEncoder();
  let i = 0;
  const body = new ReadableStream<Uint8Array>({
    pull(controller) {
      if (i < chunks.length) controller.enqueue(encoder.encode(chunks[i++]));
      else if (!keepOpen) controller.close();
      else return new Promise(() => undefined);
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}
const handlers = () => ({ onChange: vi.fn<(e: LiveEvent) => void>(), onReady: vi.fn(), onDown: vi.fn(), onUnauthorized: vi.fn() });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("connectLive", () => {
  it("sends the organization explicitly and delivers events split across chunks", async () => {
    const fetchMock = vi.fn(async () =>
      sse(["event: ready\ndata: {}\n\nevent: change\nda", 'ta: {"entity":"assignments","op":"INSERT","id":"a1","request_id":"r1"}\n\n'], true),
    );
    vi.stubGlobal("fetch", fetchMock);
    const h = handlers();
    const close = connectLive("org-9", h);
    await vi.waitFor(() => expect(h.onChange).toHaveBeenCalledOnce());
    expect(h.onChange.mock.calls[0][0]).toMatchObject({ entity: "assignments", request_id: "r1" });
    expect(h.onReady).toHaveBeenCalledWith(false);
    const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect((init.headers as Record<string, string>)["X-Organization-Id"]).toBe("org-9");
    close();
    expect(init.signal?.aborted).toBe(true); // teardown closes the HTTP stream
  });

  it("reconnects after a drop and reports it so the UI refetches everything", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let call = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => (++call === 1 ? sse(["event: ready\ndata: {}\n\n"]) : sse(["event: ready\ndata: {}\n\n"], true))),
    );
    const h = handlers();
    const close = connectLive("org-1", h);
    await vi.waitFor(() => expect(h.onDown).toHaveBeenCalled()); // first stream ended
    await vi.advanceTimersByTimeAsync(1500);
    await vi.waitFor(() => expect(h.onReady).toHaveBeenCalledTimes(2));
    expect(h.onReady.mock.calls.map((c) => c[0])).toEqual([false, true]); // second ready is "after a drop"
    close();
  });

  it("stops and signals when the server says the session is no longer authorized", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => sse(["event: unauthorized\ndata: {}\n\n"])));
    const h = handlers();
    connectLive("org-1", h);
    await vi.waitFor(() => expect(h.onUnauthorized).toHaveBeenCalledOnce());
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 401 })));
    const h2 = handlers();
    connectLive("org-1", h2);
    await vi.waitFor(() => expect(h2.onUnauthorized).toHaveBeenCalledOnce());
  });
});
