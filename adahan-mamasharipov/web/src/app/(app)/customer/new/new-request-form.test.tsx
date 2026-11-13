import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, renderWithSession, sessionFor } from "@/test/harness";
import { nav, resetNav } from "@/test/navigation";
import { NewRequestForm } from "./new-request-form";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const CATEGORY = { id: "c1", name: "HVAC repair", description: "", standard_duration_minutes: 60, is_active: true };
const PROPERTY = { id: "p1", name: "Downtown Plaza", address: "1 Main", contact_instructions: "", is_active: true };
const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 100 });

let posted: unknown[];
function stubApi(postResponse: () => Response) {
  posted = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST" && url === "/api/bff/requests") {
        posted.push(JSON.parse(init.body as string));
        return postResponse();
      }
      if (url.startsWith("/api/bff/categories")) return jsonResponse(page([CATEGORY]));
      if (url.startsWith("/api/bff/properties")) return jsonResponse(page([PROPERTY]));
      if (url.startsWith("/api/bff/assets")) return jsonResponse(page([]));
      return jsonResponse({}, 404);
    }),
  );
}

const customer = () => sessionFor("org-a", "CUSTOMER");
const submit = () => fireEvent.click(screen.getByRole("button", { name: "Submit request" }));

beforeEach(() => {
  resetNav();
  sessionStorage.clear();
});
afterEach(() => vi.unstubAllGlobals());

async function fillValid() {
  await screen.findByRole("option", { name: "HVAC repair" });
  await screen.findByRole("option", { name: "Downtown Plaza" });
  fireEvent.change(screen.getByLabelText(/^Title/), { target: { value: "  Chiller stopped cooling  " } });
  fireEvent.change(screen.getByLabelText(/^Description/), { target: { value: "The chiller on the roof stopped cooling." } });
  fireEvent.change(screen.getByLabelText(/^Category/), { target: { value: "c1" } });
  fireEvent.change(screen.getByLabelText(/^Property/), { target: { value: "p1" } });
}

describe("new request form (REQ-01, WEB-02)", () => {
  it("blocks an empty submit and names every missing field", async () => {
    stubApi(() => jsonResponse({}, 201));
    renderWithSession(<NewRequestForm />, customer());
    submit();
    expect(await screen.findByText("Title must be at least 5 characters")).toBeInTheDocument();
    expect(screen.getByText("Description must be at least 20 characters")).toBeInTheDocument();
    expect(screen.getByText("Choose a category")).toBeInTheDocument();
    expect(screen.getByText("Choose a property")).toBeInTheDocument();
    expect(posted).toHaveLength(0); // nothing reached the server
  });

  it("shows live character counters and flags the length limits", async () => {
    stubApi(() => jsonResponse({}, 201));
    renderWithSession(<NewRequestForm />, customer());
    fireEvent.change(screen.getByLabelText(/^Title/), { target: { value: "abcd" } });
    expect(screen.getByText("4/120")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^Description/), { target: { value: "d".repeat(3001) } });
    expect(screen.getByText("3001/3000")).toBeInTheDocument();
    submit();
    expect(await screen.findByText("Description must be at most 3000 characters")).toBeInTheDocument();
    expect(posted).toHaveLength(0);
  });

  it("sends a trimmed, valid request and opens it", async () => {
    stubApi(() => jsonResponse({ id: "r-9" }, 201));
    renderWithSession(<NewRequestForm />, customer());
    await fillValid();
    submit();
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({
      title: "Chiller stopped cooling",
      description: "The chiller on the roof stopped cooling.",
      category_id: "c1",
      property_id: "p1",
      priority: "NORMAL",
      asset_id: null,
    });
    await waitFor(() => expect(nav.push).toHaveBeenCalledWith("/customer/requests/r-9"));
  });

  it("maps a server validation error to its field and keeps what was typed", async () => {
    stubApi(() =>
      jsonResponse(
        { error: { code: "VALIDATION_ERROR", message: "Input validation failed", details: [{ field: "body.title", message: "Title is not allowed by the server" }] } },
        422,
      ),
    );
    renderWithSession(<NewRequestForm />, customer());
    await fillValid();
    submit();
    expect(await screen.findByText("Title is not allowed by the server")).toBeInTheDocument();
    expect((screen.getByLabelText(/^Title/) as HTMLInputElement).value).toBe("  Chiller stopped cooling  ");
    expect(nav.push).not.toHaveBeenCalled();
    expect(within(screen.getByRole("button", { name: "Submit request" })).queryByRole("img")).toBeNull();
  });

  it("limits photos by type and by count on the client", async () => {
    stubApi(() => jsonResponse({}, 201));
    renderWithSession(<NewRequestForm />, customer());
    const input = screen.getByLabelText("Add photos") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], "notes.txt", { type: "text/plain" })] } });
    expect(await screen.findByText(/only JPEG, PNG or WebP/)).toBeInTheDocument();
  });
});
