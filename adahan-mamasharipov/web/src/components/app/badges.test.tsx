import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PriorityBadge, SlaBadge, slaText, STATUS_META, StatusBadge } from "@/components/app/badges";
import type { RequestStatus, SlaOut } from "@/lib/types";

const ALL: RequestStatus[] = ["SUBMITTED", "TRIAGED", "SCHEDULED", "ACCEPTED", "IN_PROGRESS", "COMPLETED", "CLOSED", "CANCELED", "BLOCKED", "REOPENED"];
const sla = (over: Partial<SlaOut>): SlaOut => ({ due_at: null, at_risk_at: null, status: "ON_TRACK", budget_minutes: 480, paused: false, ...over });

describe("StatusBadge", () => {
  it("has one entry (label + icon + tone) for each of the 10 statuses", () => {
    expect(Object.keys(STATUS_META).sort()).toEqual([...ALL].sort());
    for (const status of ALL) {
      const { container, unmount } = render(<StatusBadge status={status} />);
      expect(screen.getByText(STATUS_META[status].label)).toBeInTheDocument();
      expect(container.querySelector("svg")).not.toBeNull(); // never colour alone
      unmount();
    }
  });
});

describe("SLA badge text (SLA-04)", () => {
  it("shows time left and overdue time in words", () => {
    expect(slaText(sla({ remaining_minutes: 200 }))).toEqual({ text: "3h 20m left", tone: "success" });
    expect(slaText(sla({ status: "AT_RISK", remaining_minutes: 90 }))).toEqual({ text: "1h 30m left", tone: "warning" });
    expect(slaText(sla({ status: "OVERDUE", remaining_minutes: -65 }))).toEqual({ text: "Overdue by 1h 05m", tone: "danger" });
    expect(slaText(sla({ status: "PAUSED" }))?.text).toBe("SLA paused");
    expect(slaText(sla({ status: "MET" }))?.tone).toBe("success");
    expect(slaText(sla({ status: "BREACHED" }))?.tone).toBe("danger");
    expect(slaText(sla({ status: null }))).toBeNull();
  });

  it("renders the text for screen readers too", () => {
    render(<SlaBadge sla={sla({ status: "OVERDUE", remaining_minutes: -65 })} />);
    expect(screen.getByText("Overdue by 1h 05m")).toBeInTheDocument();
  });
});

describe("PriorityBadge", () => {
  it("labels each priority", () => {
    render(
      <>
        <PriorityBadge priority="HIGH" />
        <PriorityBadge priority="NORMAL" />
        <PriorityBadge priority="LOW" />
      </>,
    );
    for (const label of ["High", "Normal", "Low"]) expect(screen.getByText(label)).toBeInTheDocument();
  });
});
