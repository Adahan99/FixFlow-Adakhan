import { describe, expect, it } from "vitest";
import { formatDuration, formatMoney, parseMoneyToTyiyn, tyiyinToInput, utcIsoToZonedLocal } from "@/lib/format";
import { safeNextPath } from "@/lib/next-path";
import { MAX_PHOTO_BYTES, photoProblem, requestSchema } from "@/lib/request-schema";
import { addDays, blockPosition, defaultVisitWindow, minutesFromDayStart, overlapsDay } from "@/lib/schedule";
import { bestMatch, rankCandidates } from "@/lib/smart-assign";
import type { Candidate } from "@/lib/types";

describe("money and durations", () => {
  it("formats integer tyiyn as KGS and parses user input back exactly", () => {
    expect(formatMoney(1_234_567)).toBe("KGS 12,345.67");
    expect(formatMoney(5)).toBe("KGS 0.05");
    expect(parseMoneyToTyiyn("12.5")).toBe(1250);
    expect(parseMoneyToTyiyn("0,07")).toBe(7);
    expect(parseMoneyToTyiyn("12.345")).toBeNull();
    expect(parseMoneyToTyiyn("-1")).toBeNull();
    expect(parseMoneyToTyiyn("")).toBeNull();
    expect(tyiyinToInput(1250)).toBe("12.50");
  });

  it("formats working-time durations", () => {
    expect(formatDuration(200)).toBe("3h 20m");
    expect(formatDuration(65)).toBe("1h 05m");
    expect(formatDuration(45)).toBe("45m");
    expect(formatDuration(-65)).toBe("1h 05m"); // sign is expressed by the caller ("Overdue by")
  });

  it("round-trips a datetime-local value through the organization timezone", () => {
    expect(utcIsoToZonedLocal("2026-11-13T03:00:00Z", "Asia/Bishkek")).toBe("2026-11-13T09:00");
  });
});

describe("request form limits (REQ-01)", () => {
  const valid = {
    title: "Chiller stopped",
    description: "The chiller on the roof stopped cooling.",
    category_id: "c",
    property_id: "p",
    priority: "NORMAL" as const,
  };
  const problems = (v: object) => requestSchema.safeParse(v).error?.issues.map((i) => `${i.path.join(".")}:${i.message}`) ?? [];

  it("accepts the boundaries and rejects values just outside", () => {
    expect(requestSchema.safeParse({ ...valid, title: "a".repeat(5) }).success).toBe(true);
    expect(requestSchema.safeParse({ ...valid, title: "a".repeat(120) }).success).toBe(true);
    expect(problems({ ...valid, title: "abcd" })).toContain("title:Title must be at least 5 characters");
    expect(problems({ ...valid, title: "a".repeat(121) })).toContain("title:Title must be at most 120 characters");
    expect(requestSchema.safeParse({ ...valid, description: "d".repeat(20) }).success).toBe(true);
    expect(requestSchema.safeParse({ ...valid, description: "d".repeat(3000) }).success).toBe(true);
    expect(problems({ ...valid, description: "d".repeat(19) })).toContain("description:Description must be at least 20 characters");
    expect(problems({ ...valid, description: "d".repeat(3001) })).toContain("description:Description must be at most 3000 characters");
  });

  it("requires category and property and a sane visit window", () => {
    expect(problems({ ...valid, category_id: "", property_id: "" })).toEqual(
      expect.arrayContaining(["category_id:Choose a category", "property_id:Choose a property"]),
    );
    expect(problems({ ...valid, window_start: "2026-11-16T10:00", window_end: "2026-11-16T09:00" })).toContain(
      "window_end:The window must end after it starts",
    );
  });

  it("checks photo type and size on the client", () => {
    expect(photoProblem({ name: "a.png", type: "image/png", size: 1000 })).toBeNull();
    expect(photoProblem({ name: "a.gif", type: "image/gif", size: 1000 })).toMatch(/only JPEG/);
    expect(photoProblem({ name: "big.jpg", type: "image/jpeg", size: MAX_PHOTO_BYTES + 1 })).toMatch(/10 MB/);
  });
});

describe("post-login redirect", () => {
  it("returns to the requested page only when the role may open it", () => {
    expect(safeNextPath("/dispatcher/requests?status=X", "DISPATCHER")).toBe("/dispatcher/requests?status=X");
    expect(safeNextPath("/admin/audit", "DISPATCHER")).toBe("/dispatcher");
    expect(safeNextPath("/admin/audit", "ORG_ADMIN")).toBe("/admin/audit");
    expect(safeNextPath("/customer", "CUSTOMER")).toBe("/customer");
  });

  it("never redirects off-site", () => {
    for (const evil of ["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)"]) {
      expect(safeNextPath(evil, "CUSTOMER")).toBe("/customer");
    }
  });
});

describe("schedule geometry (SCHED-07)", () => {
  const tz = "Asia/Bishkek";
  it("places blocks by organization wall-clock time", () => {
    // 04:00Z = 10:00 Bishkek; axis 06:00-21:00 (15 h).
    const pos = blockPosition("2026-11-16T04:00:00Z", "2026-11-16T06:00:00Z", tz, "2026-11-16", 360, 1260);
    expect(pos?.left).toBeCloseTo((4 / 15) * 100, 5);
    expect(pos?.width).toBeCloseTo((2 / 15) * 100, 5);
  });
  it("clips and drops blocks outside the visible range", () => {
    // 02:00-03:00 local is before the 06:00 axis start: not drawn.
    expect(blockPosition("2026-11-15T20:00:00Z", "2026-11-15T21:00:00Z", tz, "2026-11-16", 360, 1260)).toBeNull();
    // 04:00-11:00 local is clipped to start at the axis edge (06:00-11:00 = 5 of 15 hours).
    const clipped = blockPosition("2026-11-15T22:00:00Z", "2026-11-16T05:00:00Z", tz, "2026-11-16", 360, 1260);
    expect(clipped?.left).toBe(0);
    expect(clipped?.width).toBeCloseTo((5 / 15) * 100, 5);
  });
  it("does date math in whole days", () => {
    expect(addDays("2026-11-30", 1)).toBe("2026-12-01");
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
    expect(minutesFromDayStart("2026-11-17T04:00:00Z", tz, "2026-11-16")).toBe(1440 + 600);
    expect(overlapsDay("2026-11-16T20:00:00Z", "2026-11-16T22:00:00Z", tz, "2026-11-17")).toBe(true); // 02:00-04:00 next day
    expect(overlapsDay("2026-11-16T04:00:00Z", "2026-11-16T05:00:00Z", tz, "2026-11-17")).toBe(false);
  });
});

describe("default visit window", () => {
  const tz = "Asia/Bishkek";
  it("is 09:00-11:00 of the next working morning", () => {
    // Fri 2026-11-13 10:00 local (04:00Z) -> Monday 16th (weekend skipped)
    expect(defaultVisitWindow(new Date("2026-11-13T04:00:00Z"), tz)).toEqual({ start: "2026-11-16T09:00", end: "2026-11-16T11:00" });
    // Sat 2026-11-14 00:30 local -> Monday as well
    expect(defaultVisitWindow(new Date("2026-11-13T18:30:00Z"), tz).start).toBe("2026-11-16T09:00");
    // Tue 08:00 local is still before opening -> same day
    expect(defaultVisitWindow(new Date("2026-11-17T02:00:00Z"), tz).start).toBe("2026-11-17T09:00");
    // Tue 15:00 local -> Wednesday
    expect(defaultVisitWindow(new Date("2026-11-17T09:00:00Z"), tz).start).toBe("2026-11-18T09:00");
  });
});

describe("smart assign (WEB-09)", () => {
  const base: Omit<Candidate, "technician_profile_id" | "full_name" | "email"> = {
    is_active: true,
    eligible: true,
    has_skills: true,
    missing_skills: [],
    is_available: true,
    on_time_off: false,
    has_conflict: false,
    load_minutes: 0,
    reasons: [],
  };
  const cand = (name: string, over: Partial<Candidate> = {}): Candidate => ({
    ...base,
    technician_profile_id: name,
    full_name: name,
    email: `${name}@x.test`,
    ...over,
  });

  it("prefers the least loaded eligible technician and explains why", () => {
    const ranked = rankCandidates([cand("busy", { load_minutes: 480 }), cand("free", { load_minutes: 60 })], { priority: "NORMAL", slaStatus: "ON_TRACK" });
    expect(ranked[0].candidate.full_name).toBe("free");
    expect(bestMatch(ranked)?.explanation).toEqual(expect.arrayContaining(["has all required skills", "free in this time slot", "1h 00m already booked"]));
  });

  it("never picks an ineligible technician and keeps the server's reasons", () => {
    const ranked = rankCandidates(
      [cand("off", { eligible: false, is_available: false, on_time_off: true, reasons: ["On time off"] }), cand("ok", { load_minutes: 600 })],
      { priority: "LOW", slaStatus: null },
    );
    expect(bestMatch(ranked)?.candidate.full_name).toBe("ok");
    expect(ranked[1].explanation).toEqual(["On time off"]);
    expect(bestMatch(rankCandidates([cand("x", { eligible: false })], { priority: "LOW", slaStatus: null }))).toBeNull();
  });

  it("weighs load double for urgent or at-risk requests", () => {
    const list = [cand("a", { load_minutes: 120 })];
    const normal = rankCandidates(list, { priority: "NORMAL", slaStatus: "ON_TRACK" })[0];
    const urgent = rankCandidates(list, { priority: "HIGH", slaStatus: "ON_TRACK" })[0];
    const atRisk = rankCandidates(list, { priority: "NORMAL", slaStatus: "AT_RISK" })[0];
    expect(urgent.score).toBeLessThan(normal.score);
    expect(atRisk.score).toBe(urgent.score);
  });
});
