"use client";

import { useOrgQuery, useSession } from "@/components/providers";
import { api } from "@/lib/api";
import { zonedDate } from "@/lib/format";
import type {
  DailyReport,
  DistributionReport,
  FinancialsReport,
  SummaryReport,
  Timeline,
  UtilizationReport,
} from "@/lib/types";

export interface ReportFilters {
  date_from?: string;
  date_to?: string;
  category_id?: string;
  technician_id?: string;
}

export function useReports(filters: ReportFilters) {
  const q = { ...filters };
  return {
    summary: useOrgQuery(["reports", "summary", q], (s) => api<SummaryReport>("/reports/summary", { query: q, signal: s })),
    utilization: useOrgQuery(["reports", "utilization", q], (s) =>
      api<UtilizationReport>("/reports/utilization", { query: q, signal: s }),
    ),
  };
}

export function useDaily(filters: ReportFilters, days = 14) {
  const q = { date_to: filters.date_to, category_id: filters.category_id, technician_id: filters.technician_id, days };
  return useOrgQuery(["reports", "daily", q], (s) => api<DailyReport>("/reports/daily", { query: q, signal: s }));
}

export function useDistribution(filters: ReportFilters, by: "priority" | "category") {
  const q = { ...filters, by };
  return useOrgQuery(["reports", "distribution", q], (s) =>
    api<DistributionReport>("/reports/distribution", { query: q, signal: s }),
  );
}

export function useFinancials(filters: ReportFilters) {
  return useOrgQuery(["reports", "financials", filters], (s) =>
    api<FinancialsReport>("/reports/financials", { query: { ...filters }, signal: s }),
  );
}

/** Visits scheduled for today (org timezone), from the schedule endpoint. */
export function useTodayVisits() {
  const { timezone } = useSession();
  const today = zonedDate(new Date(), timezone);
  return useOrgQuery(["schedule", "today", today], (s) =>
    api<Timeline>("/schedule", { query: { from_date: today, days: 1 }, signal: s }),
  );
}
