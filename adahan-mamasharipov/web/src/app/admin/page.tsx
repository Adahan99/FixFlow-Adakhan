"use client";

import { useCallback, useEffect, useState } from "react";
import { History } from "lucide-react";
import { apiRequest, orgTimezone } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AuditEventOut, Page } from "@/lib/types";

const PAGE_SIZE = 50;

export default function AdminConsolePage() {
  const [timeZone, setTimeZone] = useState("Asia/Bishkek");
  const [events, setEvents] = useState<AuditEventOut[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchAudit = useCallback(() => {
    setLoading(true);
    setError(null);
    apiRequest<Page<AuditEventOut>>(`/audit?page=${page}&page_size=${PAGE_SIZE}`)
      .then((data) => {
        setEvents(data.items);
        setTotal(data.total);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load the audit trail"))
      .finally(() => setLoading(false));
  }, [page]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads localStorage, client-only
    setTimeZone(orgTimezone());
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on page change
    fetchAudit();
  }, [fetchAudit]);

  const lastPage = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="bg-white border-b border-slate-200 px-6 py-4">
        <h1 className="text-2xl font-bold text-slate-900">Administrator Console</h1>
        <p className="text-sm text-slate-500">Organization audit trail</p>
      </header>

      <div className="max-w-7xl w-full mx-auto p-6 flex-1">
        <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex justify-between items-center">
            <h2 className="text-sm font-bold text-slate-800 flex items-center gap-2">
              <History className="w-4 h-4" aria-hidden /> Audit trail ({total})
            </h2>
            <div className="flex items-center gap-2 text-xs">
              <button
                type="button"
                disabled={page <= 1 || loading}
                onClick={() => setPage((p) => p - 1)}
                className="px-2 py-1 border rounded disabled:opacity-50"
              >
                Previous
              </button>
              <span className="tabular-nums">
                Page {page} of {lastPage}
              </span>
              <button
                type="button"
                disabled={page >= lastPage || loading}
                onClick={() => setPage((p) => p + 1)}
                className="px-2 py-1 border rounded disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>

          {loading ? (
            <div className="p-8 text-center text-slate-500">Loading audit events...</div>
          ) : error ? (
            <div role="alert" className="p-6 text-sm text-red-700 bg-red-50 flex justify-between gap-4">
              <span>{error}</span>
              <button type="button" onClick={fetchAudit} className="px-3 py-1 border border-red-300 rounded-lg">
                Retry
              </button>
            </div>
          ) : events.length === 0 ? (
            <div className="p-8 text-center text-slate-500">No audit events yet.</div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {events.map((a) => (
                <li key={a.id} className="p-4 flex flex-wrap justify-between items-center gap-2 text-sm">
                  <div>
                    <span className="font-mono text-xs font-bold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded mr-2">
                      {a.action}
                    </span>
                    <span className="text-slate-600">
                      {a.entity_type}
                      {a.entity_id ? ` #${a.entity_id.slice(0, 8)}` : ""}
                    </span>
                  </div>
                  <span className="text-xs text-slate-500">{formatDateTime(a.created_at, timeZone)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
