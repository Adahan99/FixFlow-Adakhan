import { describe, expect, it } from "vitest";
import { prettifySummary } from "@/lib/timeline-text";

const tz = "Asia/Bishkek";

describe("timeline text for people", () => {
  it("shows visit instants in the organization timezone", () => {
    expect(prettifySummary("Visit 2026-11-16T05:00:00+00:00 - 2026-11-16T07:00:00+00:00 (SCHEDULED)", tz)).toBe(
      "Visit 16 Nov 2026, 11:00 - 16 Nov 2026, 13:00 (Scheduled)",
    );
  });
  it("labels status changes and the creation event", () => {
    expect(prettifySummary("TRIAGED → SCHEDULED", tz)).toBe("Triaged → Scheduled");
    expect(prettifySummary("- → SUBMITTED", tz)).toBe("Created as Submitted");
    expect(prettifySummary("- -> SUBMITTED", tz)).toBe("Created as Submitted"); // the API writes ASCII arrows
    expect(prettifySummary("TRIAGED -> SCHEDULED", tz)).toBe("Triaged → Scheduled");
    expect(prettifySummary("IN_PROGRESS → COMPLETED", tz)).toBe("In progress → Completed");
  });
  it("formats amounts in tyiyn as currency and leaves free text alone", () => {
    expect(prettifySummary("Estimate v1: 1000000 tyiyn", tz)).toBe("Estimate v1: KGS 10,000.00");
    expect(prettifySummary("Please call before arriving at 10.", tz)).toBe("Please call before arriving at 10.");
  });
});
