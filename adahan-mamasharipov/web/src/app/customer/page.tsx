"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Plus, Clock, AlertCircle } from "lucide-react";
import { apiRequest, orgTimezone } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Page, RequestSummary } from "@/lib/types";

export default function CustomerDashboardPage() {
  const [requests, setRequests] = useState<RequestSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [timeZone, setTimeZone] = useState("Asia/Bishkek");

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads localStorage, client-only
    setTimeZone(orgTimezone());
    apiRequest<Page<RequestSummary>>("/requests?sort_by=created_at&order=desc")
      .then((data) => setRequests(data.items))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load requests"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 p-6 max-w-6xl mx-auto">
      <div className="flex justify-between items-center mb-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Customer Portal</h1>
          <p className="text-sm text-slate-500">Track and manage your maintenance requests</p>
        </div>
        <Link
          href="/customer/new"
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg font-medium text-sm flex items-center gap-2 shadow-sm transition"
        >
          <Plus className="w-4 h-4" /> New Service Request
        </Link>
      </div>

      {loading ? (
        <div className="p-8 text-center text-slate-500">Loading requests...</div>
      ) : error ? (
        <div role="alert" className="bg-red-50 p-6 rounded-xl border border-red-200 text-sm text-red-700">
          {error}
        </div>
      ) : requests.length === 0 ? (
        <div className="bg-white p-8 rounded-xl border border-slate-200 text-center">
          <AlertCircle className="w-8 h-8 text-slate-400 mx-auto mb-2" />
          <p className="text-slate-600">No requests found yet. Submit your first request above!</p>
        </div>
      ) : (
        <div className="grid gap-4">
          {requests.map((req) => (
            <div
              key={req.id}
              className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex justify-between items-center"
            >
              <div>
                <div className="flex items-center gap-2 mb-1">
                  <span className="font-semibold text-slate-900">{req.title}</span>
                  <span className="text-xs px-2 py-0.5 rounded-full font-medium bg-slate-100 text-slate-700">
                    {req.priority}
                  </span>
                </div>
                <p className="text-sm text-slate-600 line-clamp-1">
                  {req.category_name} · {req.property_name}
                </p>
                <div className="flex items-center gap-4 text-xs text-slate-500 mt-2">
                  <span className="flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" /> SLA: {req.sla.status ?? "—"}
                  </span>
                  <span>Created: {formatDateTime(req.created_at, timeZone)}</span>
                </div>
              </div>
              <div className="text-right">
                <span className="inline-block px-3 py-1 rounded-full text-xs font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200">
                  {req.status}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
