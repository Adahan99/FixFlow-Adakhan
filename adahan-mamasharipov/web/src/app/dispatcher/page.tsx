"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Calendar, Clock, Search, AlertTriangle, X } from "lucide-react";
import { apiRequest, orgTimezone } from "@/lib/api";
import { formatDateTime, zonedLocalToUtcIso } from "@/lib/format";
import type { Candidate, Page, Priority, RequestStatus, RequestSummary } from "@/lib/types";

const STATUS_TABS: Array<RequestStatus | "ALL"> = [
  "ALL",
  "SUBMITTED",
  "TRIAGED",
  "REOPENED",
  "SCHEDULED",
  "IN_PROGRESS",
  "COMPLETED",
];

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

export default function DispatcherPage() {
  const [timeZone, setTimeZone] = useState("Asia/Bishkek");
  const [requests, setRequests] = useState<RequestSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [statusTab, setStatusTab] = useState<RequestStatus | "ALL">("ALL");
  const [searchQuery, setSearchQuery] = useState("");

  // Triage (REQ-03, LIFE-02)
  const [triageReq, setTriageReq] = useState<RequestSummary | null>(null);
  const [triageNote, setTriageNote] = useState("");
  const [newPriority, setNewPriority] = useState<Priority>("NORMAL");
  const [reason, setReason] = useState("");
  const [duplicateOfId, setDuplicateOfId] = useState("");
  const [submittingTriage, setSubmittingTriage] = useState(false);
  const [triageError, setTriageError] = useState<string | null>(null);

  // Scheduling (SCHED-02..05)
  const [scheduleReq, setScheduleReq] = useState<RequestSummary | null>(null);
  const [visitStart, setVisitStart] = useState("");
  const [visitEnd, setVisitEnd] = useState("");
  const [candidates, setCandidates] = useState<Candidate[] | null>(null);
  const [selectedTechId, setSelectedTechId] = useState("");
  const [loadingCandidates, setLoadingCandidates] = useState(false);
  const [submittingSchedule, setSubmittingSchedule] = useState(false);
  const [scheduleError, setScheduleError] = useState<string | null>(null);

  const fetchRequests = useCallback(() => {
    setLoading(true);
    setListError(null);
    const params = new URLSearchParams({ page_size: "50", sort_by: "created_at", order: "desc" });
    if (statusTab !== "ALL") params.set("status", statusTab);
    if (searchQuery.trim()) params.set("q", searchQuery.trim());

    apiRequest<Page<RequestSummary>>(`/requests?${params.toString()}`)
      .then((data) => {
        setRequests(data.items);
        setTotal(data.total);
      })
      .catch((err: unknown) => setListError(errorText(err, "Failed to load requests")))
      .finally(() => setLoading(false));
    // searchQuery is applied on explicit submit only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusTab]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads localStorage, client-only
    setTimeZone(orgTimezone());
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on filter change
    fetchRequests();
  }, [fetchRequests]);

  const openTriage = (req: RequestSummary) => {
    setTriageReq(req);
    setTriageNote("");
    setNewPriority(req.priority);
    setReason("");
    setDuplicateOfId("");
    setTriageError(null);
  };

  const handleTriageSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!triageReq) return;
    setSubmittingTriage(true);
    setTriageError(null);

    try {
      const changes: Record<string, string> = {};
      if (newPriority !== triageReq.priority) changes.priority = newPriority;
      if (duplicateOfId.trim()) changes.duplicate_of_id = duplicateOfId.trim();
      if (triageNote.trim()) changes.note = triageNote.trim();
      if (reason.trim()) changes.reason = reason.trim();
      if (Object.keys(changes).length > 0) {
        await apiRequest(`/requests/${triageReq.id}/triage`, {
          method: "PATCH",
          body: JSON.stringify(changes),
        });
      }
      if (triageReq.status !== "TRIAGED") {
        await apiRequest(`/requests/${triageReq.id}/transitions`, {
          method: "POST",
          body: JSON.stringify({ to_status: "TRIAGED" }),
        });
      }
      setTriageReq(null);
      fetchRequests();
    } catch (err: unknown) {
      setTriageError(errorText(err, "Triage failed"));
    } finally {
      setSubmittingTriage(false);
    }
  };

  const openSchedule = (req: RequestSummary) => {
    setScheduleReq(req);
    setVisitStart("");
    setVisitEnd("");
    setCandidates(null);
    setSelectedTechId("");
    setScheduleError(null);
  };

  const loadCandidates = async () => {
    if (!scheduleReq || !visitStart || !visitEnd) return;
    setLoadingCandidates(true);
    setScheduleError(null);
    try {
      const params = new URLSearchParams({
        start_at: zonedLocalToUtcIso(visitStart, timeZone),
        end_at: zonedLocalToUtcIso(visitEnd, timeZone),
        page_size: "100",
      });
      const page = await apiRequest<Page<Candidate>>(
        `/requests/${scheduleReq.id}/candidates?${params.toString()}`,
      );
      setCandidates(page.items);
      setSelectedTechId(page.items.find((c) => c.eligible)?.technician_profile_id ?? "");
    } catch (err: unknown) {
      setCandidates(null);
      setScheduleError(errorText(err, "Failed to load candidates"));
    } finally {
      setLoadingCandidates(false);
    }
  };

  const handleScheduleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scheduleReq || !selectedTechId) return;
    setSubmittingSchedule(true);
    setScheduleError(null);

    try {
      await apiRequest("/assignments", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          service_request_id: scheduleReq.id,
          technician_profile_id: selectedTechId,
          start_at: zonedLocalToUtcIso(visitStart, timeZone),
          end_at: zonedLocalToUtcIso(visitEnd, timeZone),
        }),
      });
      setScheduleReq(null);
      fetchRequests();
    } catch (err: unknown) {
      setScheduleError(errorText(err, "Scheduling failed"));
    } finally {
      setSubmittingSchedule(false);
    }
  };

  const priorityChanged = triageReq !== null && newPriority !== triageReq.priority;

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="bg-white border-b border-slate-200 px-6 py-4 flex flex-wrap justify-between items-center gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dispatcher Workstation</h1>
          <p className="text-sm text-slate-500">Triage requests, assign qualified technicians, monitor SLA</p>
        </div>
        <Link
          href="/dispatcher/schedule"
          className="px-4 py-2 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 font-medium text-sm rounded-lg flex items-center gap-2 border border-indigo-200"
        >
          <Calendar className="w-4 h-4" /> Schedule Timeline
        </Link>
      </header>

      <div className="max-w-7xl w-full mx-auto p-6 flex-1">
        <div className="flex flex-col sm:flex-row justify-between items-center gap-4 mb-6">
          <div className="flex items-center gap-2 overflow-x-auto w-full sm:w-auto">
            {STATUS_TABS.map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setStatusTab(tab)}
                aria-pressed={statusTab === tab}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition ${
                  statusTab === tab
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
                }`}
              >
                {tab}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              fetchRequests();
            }}
            className="relative w-full sm:w-72"
          >
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" aria-hidden />
            <input
              type="search"
              aria-label="Search by ID, title or address"
              placeholder="Search ID, title or address..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </form>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          {loading ? (
            <div className="p-12 text-center text-slate-500">Loading requests...</div>
          ) : listError ? (
            <div role="alert" className="p-6 text-sm text-red-700 bg-red-50 flex items-center justify-between gap-4">
              <span>{listError}</span>
              <button type="button" onClick={fetchRequests} className="px-3 py-1 border border-red-300 rounded-lg">
                Retry
              </button>
            </div>
          ) : requests.length === 0 ? (
            <div className="p-12 text-center text-slate-500">No requests found in this view.</div>
          ) : (
            <div className="overflow-x-auto">
              <p className="px-6 pt-3 text-xs text-slate-500">
                Showing {requests.length} of {total}
              </p>
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 text-xs font-semibold uppercase">
                  <tr>
                    <th className="px-6 py-3">ID / Title</th>
                    <th className="px-6 py-3">Priority</th>
                    <th className="px-6 py-3">Status</th>
                    <th className="px-6 py-3">SLA</th>
                    <th className="px-6 py-3">Created</th>
                    <th className="px-6 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {requests.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50 transition">
                      <td className="px-6 py-4">
                        <div className="font-semibold text-slate-900 line-clamp-1">{r.title}</div>
                        <div className="text-xs text-slate-500">
                          #{r.id.slice(0, 8)} · {r.property_name}
                        </div>
                      </td>
                      <td className="px-6 py-4 text-xs font-semibold">{r.priority}</td>
                      <td className="px-6 py-4">
                        <span className="inline-block px-2.5 py-1 rounded-full text-xs font-medium bg-slate-100 text-slate-800">
                          {r.status}
                        </span>
                      </td>
                      <td className="px-6 py-4">
                        <span className="inline-flex items-center gap-1 text-xs font-medium">
                          <Clock className="w-3.5 h-3.5" aria-hidden />
                          {r.sla.status ?? "—"}
                          {r.sla.due_at && (
                            <span className="text-slate-500"> · due {formatDateTime(r.sla.due_at, timeZone)}</span>
                          )}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-xs text-slate-500">{formatDateTime(r.created_at, timeZone)}</td>
                      <td className="px-6 py-4 text-right space-x-2">
                        {(r.status === "SUBMITTED" || r.status === "REOPENED") && (
                          <button
                            type="button"
                            onClick={() => openTriage(r)}
                            className="px-3 py-1 bg-amber-600 hover:bg-amber-700 text-white rounded text-xs font-medium transition"
                          >
                            Triage
                          </button>
                        )}
                        {r.status === "TRIAGED" && (
                          <button
                            type="button"
                            onClick={() => openSchedule(r)}
                            className="px-3 py-1 bg-indigo-600 hover:bg-indigo-700 text-white rounded text-xs font-medium transition"
                          >
                            Schedule
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {triageReq && (
        <div role="dialog" aria-modal="true" aria-labelledby="triage-title" className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl shadow-xl max-w-lg w-full p-6">
            <div className="flex justify-between items-center mb-4">
              <h2 id="triage-title" className="text-lg font-bold text-slate-900">
                Triage Service Request
              </h2>
              <button type="button" aria-label="Close" onClick={() => setTriageReq(null)} className="text-slate-500 hover:text-slate-700">
                <X className="w-5 h-5" />
              </button>
            </div>

            {triageError && (
              <div role="alert" className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg">
                {triageError}
              </div>
            )}

            <form onSubmit={handleTriageSubmit} className="space-y-4">
              <p className="text-sm font-semibold text-slate-800">{triageReq.title}</p>

              <div>
                <label htmlFor="triage-priority" className="block text-xs font-medium text-slate-700 mb-1">
                  Priority
                </label>
                <select
                  id="triage-priority"
                  value={newPriority}
                  onChange={(e) => setNewPriority(e.target.value as Priority)}
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white"
                >
                  <option value="LOW">LOW</option>
                  <option value="NORMAL">NORMAL</option>
                  <option value="HIGH">HIGH</option>
                </select>
              </div>

              {priorityChanged && (
                <div>
                  <label htmlFor="triage-reason" className="block text-xs font-medium text-slate-700 mb-1">
                    Reason for priority change <span className="text-red-600">*</span>
                  </label>
                  <input
                    id="triage-reason"
                    type="text"
                    required
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    className="w-full px-3 py-2 border rounded-lg text-sm"
                  />
                </div>
              )}

              <div>
                <label htmlFor="triage-dup" className="block text-xs font-medium text-slate-700 mb-1">
                  Duplicate of request ID (optional)
                </label>
                <input
                  id="triage-dup"
                  type="text"
                  placeholder="UUID of the original request"
                  value={duplicateOfId}
                  onChange={(e) => setDuplicateOfId(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm"
                />
              </div>

              <div>
                <label htmlFor="triage-note" className="block text-xs font-medium text-slate-700 mb-1">
                  Triage note (optional)
                </label>
                <textarea
                  id="triage-note"
                  rows={3}
                  value={triageNote}
                  onChange={(e) => setTriageNote(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm"
                />
              </div>

              <div className="pt-4 border-t flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setTriageReq(null)}
                  className="px-4 py-2 border rounded-lg text-sm text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingTriage}
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium disabled:opacity-50"
                >
                  {submittingTriage ? "Saving..." : "Mark as triaged"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {scheduleReq && (
        <div role="dialog" aria-modal="true" aria-labelledby="schedule-title" className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl shadow-xl max-w-lg w-full p-6 max-h-[90vh] overflow-y-auto">
            <div className="flex justify-between items-center mb-4">
              <h2 id="schedule-title" className="text-lg font-bold text-slate-900">
                Schedule Technician Visit
              </h2>
              <button type="button" aria-label="Close" onClick={() => setScheduleReq(null)} className="text-slate-500 hover:text-slate-700">
                <X className="w-5 h-5" />
              </button>
            </div>

            {scheduleError && (
              <div role="alert" className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 flex-shrink-0" aria-hidden />
                <span>{scheduleError}</span>
              </div>
            )}

            <form onSubmit={handleScheduleSubmit} className="space-y-4">
              <p className="text-sm font-semibold text-slate-800">{scheduleReq.title}</p>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="visit-start" className="block text-xs font-medium text-slate-700 mb-1">
                    Visit start ({timeZone})
                  </label>
                  <input
                    id="visit-start"
                    type="datetime-local"
                    required
                    value={visitStart}
                    onChange={(e) => {
                      setVisitStart(e.target.value);
                      setCandidates(null);
                    }}
                    className="w-full px-3 py-2 border rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="visit-end" className="block text-xs font-medium text-slate-700 mb-1">
                    Visit end (at least 30 min)
                  </label>
                  <input
                    id="visit-end"
                    type="datetime-local"
                    required
                    value={visitEnd}
                    onChange={(e) => {
                      setVisitEnd(e.target.value);
                      setCandidates(null);
                    }}
                    className="w-full px-3 py-2 border rounded-lg text-sm"
                  />
                </div>
              </div>

              <button
                type="button"
                onClick={loadCandidates}
                disabled={!visitStart || !visitEnd || loadingCandidates}
                className="px-3 py-1.5 border border-slate-300 rounded-lg text-sm disabled:opacity-50"
              >
                {loadingCandidates ? "Checking..." : "Check technicians"}
              </button>

              {candidates && (
                <fieldset className="space-y-2">
                  <legend className="text-xs font-medium text-slate-700 mb-1">Technician</legend>
                  {candidates.length === 0 && <p className="text-sm text-slate-500">No technicians in this organization.</p>}
                  {candidates.map((c) => (
                    <label
                      key={c.technician_profile_id}
                      className={`flex items-start gap-2 p-2 border rounded-lg text-sm ${c.eligible ? "" : "opacity-60"}`}
                    >
                      <input
                        type="radio"
                        name="technician"
                        value={c.technician_profile_id}
                        disabled={!c.eligible}
                        checked={selectedTechId === c.technician_profile_id}
                        onChange={() => setSelectedTechId(c.technician_profile_id)}
                        className="mt-1"
                      />
                      <span>
                        <span className="font-medium">{c.full_name}</span>{" "}
                        <span className="text-xs text-slate-500">· load {c.load_minutes} min</span>
                        {!c.eligible && <span className="block text-xs text-red-700">Not eligible: {c.reasons.join("; ")}</span>}
                      </span>
                    </label>
                  ))}
                </fieldset>
              )}

              <div className="pt-4 border-t flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setScheduleReq(null)}
                  className="px-4 py-2 border rounded-lg text-sm text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingSchedule || !selectedTechId}
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium disabled:opacity-50"
                >
                  {submittingSchedule ? "Scheduling..." : "Assign & Schedule"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
