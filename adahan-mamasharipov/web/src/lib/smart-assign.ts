import { formatDuration } from "@/lib/format";
import type { Candidate, Priority } from "@/lib/types";

export interface Ranked {
  candidate: Candidate;
  score: number;
  /** Human-readable reasons shown next to "Assign best match" (WEB-09). */
  explanation: string[];
}

/**
 * Smart assign (WEB-09): ranks technicians for one visit window.
 *
 * Hard rules first - only eligible candidates (required skills, free in the window, no time off,
 * no conflict) can win; ineligible ones keep their server-given reasons and sink to the bottom.
 * Among eligible technicians the score rewards a free slot and penalizes load (working minutes
 * already booked). When the request is high priority or its SLA is at risk/overdue, load counts
 * double so the least busy technician is preferred to finish sooner.
 */
export function rankCandidates(
  candidates: Candidate[],
  context: { priority: Priority; slaStatus: string | null },
): Ranked[] {
  const urgent = context.priority === "HIGH" || context.slaStatus === "AT_RISK" || context.slaStatus === "OVERDUE";
  const loadWeight = urgent ? 2 : 1;
  const ranked = candidates.map<Ranked>((c) => {
    const explanation: string[] = [];
    if (!c.eligible) {
      return { candidate: c, score: -1000 - c.load_minutes, explanation: c.reasons };
    }
    let score = 1000;
    if (c.has_skills) explanation.push("has all required skills");
    if (c.is_available) {
      score += 100;
      explanation.push("free in this time slot");
    }
    score -= (c.load_minutes / 60) * 10 * loadWeight;
    explanation.push(c.load_minutes === 0 ? "no other work booked" : `${formatDuration(c.load_minutes)} already booked`);
    if (urgent) explanation.push("urgent request: least busy technician preferred");
    return { candidate: c, score, explanation };
  });
  return ranked.sort((a, b) => b.score - a.score || a.candidate.full_name.localeCompare(b.candidate.full_name));
}

export function bestMatch(ranked: Ranked[]): Ranked | null {
  return ranked.find((r) => r.candidate.eligible) ?? null;
}
