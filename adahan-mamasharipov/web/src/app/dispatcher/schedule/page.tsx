"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowLeft, ChevronLeft, ChevronRight, Clock, User } from "lucide-react";
import { apiRequest, orgTimezone } from "@/lib/api";
import { formatDateTime, formatTime, zonedDate } from "@/lib/format";
import type { Timeline } from "@/lib/types";

function shiftIsoDate(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export default function DispatcherSchedulePage() {
  const [viewMode, setViewMode] = useState<"day" | "week">("day");
  const [fromDate, setFromDate] = useState<string | null>(null);
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // "Today" is the organization's calendar day, not the browser's (DATA-03).
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads localStorage, client-only
    setFromDate(zonedDate(new Date(), orgTimezone()));
  }, []);

  const fetchTimeline = useCallback(() => {
    if (!fromDate) return;
    setLoading(true);
    setError(null);
    const days = viewMode === "day" ? 1 : 7;
    apiRequest<Timeline>(`/schedule?from_date=${fromDate}&days=${days}`)
      .then(setTimeline)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load the schedule"))
      .finally(() => setLoading(false));
  }, [fromDate, viewMode]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on range change
    fetchTimeline();
  }, [fetchTimeline]);

  const step = viewMode === "day" ? 1 : 7;
  const tz = timeline?.timezone ?? orgTimezone();

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="bg-white border-b border-slate-200 px-6 py-4 flex flex-wrap justify-between items-center gap-4">
        <div className="flex items-center gap-4">
          <Link
            href="/dispatcher"
            aria-label="Back to dispatcher workstation"
            className="p-2 text-slate-500 hover:text-slate-800 rounded-lg border border-slate-200"
          >
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Technician Schedule</h1>
            <p className="text-xs text-slate-500">Visits and load per technician ({tz})</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center bg-white border border-slate-200 rounded-lg shadow-sm">
            <button
              type="button"
              aria-label="Previous period"
              disabled={!fromDate}
              onClick={() => fromDate && setFromDate(shiftIsoDate(fromDate, -step))}
              className="p-2 hover:bg-slate-100 text-slate-600 rounded-l-lg"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="px-4 text-xs font-semibold text-slate-700 min-w-36 text-center">
              {fromDate ?? "…"}
              {viewMode === "week" && fromDate ? ` – ${shiftIsoDate(fromDate, 6)}` : ""}
            </span>
            <button
              type="button"
              aria-label="Next period"
              disabled={!fromDate}
              onClick={() => fromDate && setFromDate(shiftIsoDate(fromDate, step))}
              className="p-2 hover:bg-slate-100 text-slate-600 rounded-r-lg"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          <div className="flex bg-slate-100 p-1 rounded-lg border border-slate-200">
            {(["day", "week"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                aria-pressed={viewMode === mode}
                onClick={() => setViewMode(mode)}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition ${
                  viewMode === mode ? "bg-white shadow-sm text-slate-800" : "text-slate-500"
                }`}
              >
                {mode === "day" ? "Day" : "Week"}
              </button>
            ))}
          </div>
        </div>
      </header>

      <div className="flex-1 max-w-7xl w-full mx-auto p-6">
        {loading ? (
          <div className="p-12 text-center text-slate-500">Loading schedule...</div>
        ) : error ? (
          <div role="alert" className="p-6 text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl flex justify-between gap-4">
            <span>{error}</span>
            <button type="button" onClick={fetchTimeline} className="px-3 py-1 border border-red-300 rounded-lg">
              Retry
            </button>
          </div>
        ) : !timeline || timeline.technicians.length === 0 ? (
          <div className="p-12 text-center text-slate-500 bg-white rounded-xl border border-slate-200">
            No active technicians in this organization.
          </div>
        ) : (
          <div className="grid gap-4">
            {timeline.technicians.map((t) => (
              <section key={t.technician_profile_id} className="bg-white rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap justify-between items-center gap-2 mb-3">
                  <h2 className="font-semibold text-sm text-slate-900 flex items-center gap-1.5">
                    <User className="w-4 h-4 text-indigo-600" aria-hidden />
                    {t.full_name}
                  </h2>
                  <span className="text-xs text-slate-500 tabular-nums">
                    {t.assigned_minutes} of {t.available_minutes} available min
                    {t.utilization_percent !== null ? ` (${t.utilization_percent}%)` : ""}
                  </span>
                </div>
                {t.assignments.length === 0 ? (
                  <p className="text-xs text-slate-500">No visits in this period.</p>
                ) : (
                  <ul className="grid gap-2">
                    {t.assignments.map((a) => (
                      <li
                        key={a.id}
                        className={`border rounded-lg p-2 text-xs flex flex-wrap justify-between gap-2 ${
                          a.issues.length > 0 ? "border-red-400" : "border-indigo-200 bg-indigo-50"
                        }`}
                      >
                        <span className="font-semibold text-slate-900">{a.request_title}</span>
                        <span className="flex items-center gap-1 text-slate-700 tabular-nums">
                          <Clock className="w-3 h-3" aria-hidden />
                          {viewMode === "week" ? formatDateTime(a.start_at, tz) : formatTime(a.start_at, tz)} –{" "}
                          {formatTime(a.end_at, tz)}
                        </span>
                        <span className="px-1.5 py-0.5 rounded bg-slate-800 text-white">{a.status}</span>
                        {a.issues.length > 0 && (
                          <span className="w-full flex items-center gap-1 text-red-700">
                            <AlertTriangle className="w-3 h-3" aria-hidden /> {a.issues.join("; ")}
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
