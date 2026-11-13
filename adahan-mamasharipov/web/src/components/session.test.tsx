import { useQueryClient } from "@tanstack/react-query";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useOrgQuery, useSession } from "@/components/providers";
import { api } from "@/lib/api";
import { useSave } from "@/lib/mutations";
import { jsonResponse, membership, renderWithSession, sessionFor } from "@/test/harness";
import { nav, resetNav } from "@/test/navigation";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

beforeEach(resetNav);
afterEach(() => vi.unstubAllGlobals());

function Items() {
  const query = useOrgQuery(["items"], () => api<{ items: string[] }>("/items"));
  const add = useSave({ fn: () => api("/items", { method: "POST", body: { name: "new" } }), success: "Added" });
  return (
    <div>
      <ul>{query.data?.items.map((i) => <li key={i}>{i}</li>)}</ul>
      <button onClick={() => add.mutate(undefined)}>Add item</button>
    </div>
  );
}

describe("data refresh after a mutation", () => {
  it("shows the new data without a page reload", async () => {
    const items = ["item 1"];
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        items.push("item 2");
        return jsonResponse({}, 201);
      }
      return jsonResponse({ items: [...items] });
    });
    vi.stubGlobal("fetch", fetchMock);
    renderWithSession(<Items />);

    expect(await screen.findByText("item 1")).toBeInTheDocument();
    expect(screen.queryByText("item 2")).not.toBeInTheDocument();

    fireEvent.click(screen.getByText("Add item"));
    expect(await screen.findByText("item 2")).toBeInTheDocument(); // refetched by invalidation
    expect(fetchMock.mock.calls.filter(([, i]) => (i as RequestInit | undefined)?.method !== "POST")).toHaveLength(2);
    expect(nav.refresh).not.toHaveBeenCalled(); // no router reload involved
  });
});

function OrgProbe({ onClient }: { onClient: (c: ReturnType<typeof useQueryClient>) => void }) {
  const { orgId, switchOrg } = useSession();
  const client = useQueryClient();
  onClient(client);
  const query = useOrgQuery(["items"], () => api<{ items: string[] }>("/items"));
  return (
    <div>
      <p data-testid="org">{orgId}</p>
      <ul>{query.data?.items.map((i) => <li key={i}>{i}</li>)}</ul>
      <button onClick={() => void switchOrg("org-b")}>Switch</button>
    </div>
  );
}

describe("organization switch (WEB-07)", () => {
  it("clears the whole cache and loads data of the new organization only", async () => {
    const orgHeaders: string[] = [];
    const b = membership("org-b", "DISPATCHER");
    const session = sessionFor("org-a", "DISPATCHER", [b]);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/api/session/org") return jsonResponse({ ...session, current: b });
        const org = (init?.headers as Record<string, string>)["X-Organization-Id"];
        orgHeaders.push(org);
        return jsonResponse({ items: [org === "org-a" ? "A-only item" : "B-only item"] });
      }),
    );
    let client!: ReturnType<typeof useQueryClient>;
    renderWithSession(<OrgProbe onClient={(c) => (client = c)} />, session);

    expect(await screen.findByText("A-only item")).toBeInTheDocument();
    expect(client.getQueryCache().getAll().some((q) => q.queryKey[0] === "org-a")).toBe(true);

    fireEvent.click(screen.getByText("Switch"));
    expect(await screen.findByText("B-only item")).toBeInTheDocument();
    expect(screen.queryByText("A-only item")).not.toBeInTheDocument();
    expect(screen.getByTestId("org")).toHaveTextContent("org-b");
    // Nothing of organization A survived in the cache, and the new requests carried org B.
    expect(client.getQueryCache().getAll().every((q) => q.queryKey[0] === "org-b")).toBe(true);
    expect(orgHeaders.at(-1)).toBe("org-b");
    await waitFor(() => expect(nav.push).toHaveBeenCalledWith("/dispatcher"));
  });
});
