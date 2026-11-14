// Live updates (API-06, WEB-08): a fetch-based Server-Sent Events reader. EventSource cannot send
// headers, and the stream must be scoped to the organization the page is showing, so the
// organization header is sent explicitly. Events carry ids only; the UI re-reads through REST.

export interface LiveEvent {
  entity: string | null;
  op: string | null;
  id: string | null;
  request_id: string | null;
}

/** Query-key prefixes (after the organization id) that an event makes stale. `null` = everything. */
export function staleKeys(event: Pick<LiveEvent, "entity" | "request_id">): string[][] | null {
  const one = event.request_id ? [["request", event.request_id]] : [["request"]];
  switch (event.entity) {
    case "service_requests":
      return [["requests"], ...one, ["reports"], ["schedule"], ["plans"], ["asset"]];
    case "assignments":
      return [["requests"], ...one, ["schedule"], ["reports"]];
    case "estimates":
      return [...one, ["reports"]];
    case "material_usages":
      return [...one, ["reports"], ["inventory"]];
    case "work_notes":
    case "evidence_files":
    case "feedback":
      return one;
    case "notifications":
      return [["notifications"]];
    default:
      return null; // unknown entity: refetch everything rather than risk stale data
  }
}

export interface LiveHandlers {
  onChange: (event: LiveEvent) => void;
  /** Connected (first time or after a drop); `afterDrop` means events may have been missed. */
  onReady: (afterDrop: boolean) => void;
  onDown: () => void;
  onUnauthorized: () => void;
}

/** Parses one SSE block ("event: x\ndata: {...}") into its parts. */
export function parseBlock(block: string): { event: string; data: string } | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith(":") || line === "") continue;
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).trim());
  }
  return data.length || event !== "message" ? { event, data: data.join("\n") } : null;
}

const RETRY_MIN_MS = 1000;
const RETRY_MAX_MS = 15000;

/**
 * Connects and keeps reconnecting with backoff until the returned function is called (organization
 * switch, logout, unmount). Aborting closes the HTTP stream, which the server notices and cleans up.
 */
export function connectLive(orgId: string, handlers: LiveHandlers, url = "/api/bff/stream"): () => void {
  const controller = new AbortController();
  let wasDown = false;

  async function run() {
    let delay = RETRY_MIN_MS;
    while (!controller.signal.aborted) {
      try {
        const response = await fetch(url, {
          headers: { "X-Organization-Id": orgId, Accept: "text/event-stream" },
          signal: controller.signal,
          cache: "no-store",
        });
        if (response.status === 401 || response.status === 403) return handlers.onUnauthorized();
        if (!response.ok || !response.body) throw new Error(`stream status ${response.status}`);
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
          let index: number;
          while ((index = buffer.indexOf("\n\n")) !== -1) {
            const parsed = parseBlock(buffer.slice(0, index));
            buffer = buffer.slice(index + 2);
            if (!parsed) continue;
            if (parsed.event === "ready") {
              delay = RETRY_MIN_MS;
              handlers.onReady(wasDown);
              wasDown = false;
            } else if (parsed.event === "unauthorized") {
              return handlers.onUnauthorized();
            } else if (parsed.event === "change") {
              try {
                handlers.onChange(JSON.parse(parsed.data) as LiveEvent);
              } catch {
                handlers.onChange({ entity: null, op: null, id: null, request_id: null });
              }
            }
          }
        }
        throw new Error("stream ended");
      } catch {
        if (controller.signal.aborted) return;
        wasDown = true;
        handlers.onDown();
        await new Promise((resolve) => setTimeout(resolve, delay));
        delay = Math.min(delay * 2, RETRY_MAX_MS);
      }
    }
  }
  void run();
  return () => controller.abort();
}
