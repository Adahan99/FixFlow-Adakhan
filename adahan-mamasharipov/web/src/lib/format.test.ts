import { describe, expect, it } from "vitest";
import { formatDateTime, formatTime, zonedDate, zonedLocalToUtcIso } from "@/lib/format";

describe("organization timezone formatting (DATA-03)", () => {
  it("shows UTC instants in the organization timezone, not the browser one", () => {
    // 03:00 UTC is 09:00 in Asia/Bishkek (UTC+06:00).
    expect(formatTime("2026-11-13T03:00:00Z", "Asia/Bishkek")).toBe("09:00");
    expect(formatDateTime("2026-11-13T03:00:00Z", "Asia/Bishkek")).toBe("13 Nov 2026, 09:00");
  });

  it("reads datetime-local input as organization wall-clock time", () => {
    expect(zonedLocalToUtcIso("2026-11-13T09:00", "Asia/Bishkek")).toBe("2026-11-13T03:00:00.000Z");
    expect(zonedLocalToUtcIso("2026-07-01T12:00", "Europe/Berlin")).toBe("2026-07-01T10:00:00.000Z");
  });

  it("rejects malformed local values instead of guessing", () => {
    expect(() => zonedLocalToUtcIso("13/11/2026 09:00", "Asia/Bishkek")).toThrow();
  });

  it("computes the calendar date in the organization timezone", () => {
    // 20:00 UTC on the 12th is already the 13th in Bishkek.
    expect(zonedDate(new Date("2026-11-12T20:00:00Z"), "Asia/Bishkek")).toBe("2026-11-13");
  });
});
