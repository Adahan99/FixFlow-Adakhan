import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FilterBar } from "@/components/app/filter-bar";
import { nav, resetNav } from "@/test/navigation";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const FILTERS = [
  { key: "status", label: "Status", options: [{ value: "SCHEDULED", label: "Scheduled" }, { value: "CLOSED", label: "Closed" }] },
  { key: "priority", label: "Priority", options: [{ value: "HIGH", label: "High" }] },
];
const lastUrl = () => nav.replace.mock.calls.at(-1)?.[0] as string;

beforeEach(() => {
  resetNav();
  nav.path = "/dispatcher/requests";
  vi.useFakeTimers();
});
afterEach(() => vi.useRealTimers());

describe("FilterBar: filter state lives in the URL", () => {
  it("selecting a filter updates the query string and resets the page", () => {
    nav.params = new URLSearchParams("page=3");
    render(<FilterBar filters={FILTERS} />);
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "SCHEDULED" } });
    expect(lastUrl()).toBe("/dispatcher/requests?status=SCHEDULED"); // page=3 was dropped
  });

  it("typing in search is debounced into a single URL update", () => {
    render(<FilterBar filters={FILTERS} searchPlaceholder="Search by ID, title or address" />);
    const input = screen.getByLabelText("Search by ID, title or address");
    fireEvent.change(input, { target: { value: "boi" } });
    fireEvent.change(input, { target: { value: "boiler" } });
    expect(nav.replace).not.toHaveBeenCalled();
    act(() => void vi.advanceTimersByTime(400));
    expect(nav.replace).toHaveBeenCalledTimes(1);
    expect(lastUrl()).toBe("/dispatcher/requests?q=boiler");
  });

  it("shows chips for active filters, removes one, and clears everything", () => {
    nav.params = new URLSearchParams("status=SCHEDULED&priority=HIGH&q=pump&page=2");
    render(<FilterBar filters={FILTERS} />);
    expect(screen.getByLabelText("Remove filter Status: Scheduled")).toBeInTheDocument();
    expect(screen.getByLabelText("Remove filter Priority: High")).toBeInTheDocument();
    expect(screen.getByLabelText("Remove filter Search: pump")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Remove filter Priority: High"));
    expect(lastUrl()).toBe("/dispatcher/requests?status=SCHEDULED&q=pump"); // other filters stay, page reset

    fireEvent.click(screen.getByRole("button", { name: "Clear all" }));
    expect(lastUrl()).toBe("/dispatcher/requests");
  });

  it("restores the controls from the URL (shareable links)", () => {
    nav.params = new URLSearchParams("status=CLOSED&q=roof");
    render(<FilterBar filters={FILTERS} />);
    expect((screen.getByLabelText("Status") as HTMLSelectElement).value).toBe("CLOSED");
    expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("roof");
  });
});
