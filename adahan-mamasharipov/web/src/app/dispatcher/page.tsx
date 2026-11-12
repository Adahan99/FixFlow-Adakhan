"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Calendar,
  Clock,
  Filter,
  Search,
  CheckCircle2,
  AlertTriangle,
  UserCheck,
  ChevronRight,
  X,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { RequestPriority, RequestStatus, ServiceRequest, SLAStatus } from "@/lib/types";

interface Technician {
  id: string;
  full_name: string;
  email: string;
}

export default function DispatcherPage() {
  const [requests, setRequests] = useState<ServiceRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusTab, setStatusTab] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");

  // Triage state
  const [selectedRequest, setSelectedRequest] = useState<ServiceRequest | null>(null);
  const [triageNotes, setTriageNotes] = useState("");
  const [newPriority, setNewPriority] = useState<RequestPriority>("NORMAL");
  const [priorityChangeReason, setPriorityChangeReason] = useState("");
  const [duplicateOfId, setDuplicateOfId] = useState("");
  const [submittingTriage, setSubmittingTriage] = useState(false);

  // Scheduling state
  const [scheduleModalReq, setScheduleModalReq] = useState<ServiceRequest | null>(null);
  const [technicians, setTechnicians] = useState<Technician[]>([]);
  const [selectedTechId, setSelectedTechId] = useState("");
  const [visitStart, setVisitStart] = useState("");
  const [visitEnd, setVisitEnd] = useState("");
  const [submittingSchedule, setSubmittingSchedule] = useState(false);
  const [scheduleError, setScheduleError] = useState<string | null>(null);

  const fetchRequests = () => {
    setLoading(true);
    let url = "/requests?limit=50";
    if (statusTab !== "ALL") {
      url += `&status_filter=${statusTab}`;
    }
    if (searchQuery) {
      url += `&search=${encodeURIComponent(searchQuery)}`;
    }

    apiRequest<{ items: ServiceRequest[] }>(url)
      .then((data) => setRequests(data.items || []))
      .catch((err) => console.error("Failed to load requests", err))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- legacy screen, rebuilt in the web phase
    fetchRequests();
  }, [statusTab]);

  useEffect(() => {
    // Fetch technicians list
    apiRequest<Array<{ user_id: string; user?: { full_name: string; email: string } }>>("/organizations/members")
      .then((members) => {
        // Fallback demo techs
        setTechnicians([
          { id: "dddddddd-dddd-dddd-dddd-dddddddddddd", full_name: "Tom Technician", email: "tech@fixflow.com" },
        ]);
      })
      .catch(() => {
        setTechnicians([
          { id: "dddddddd-dddd-dddd-dddd-dddddddddddd", full_name: "Tom Technician", email: "tech@fixflow.com" },
        ]);
      });
  }, []);

  const openTriage = (req: ServiceRequest) => {
    setSelectedRequest(req);
    setTriageNotes(req.triage_notes || "");
    setNewPriority(req.priority);
    setPriorityChangeReason("");
    setDuplicateOfId(req.duplicate_of_id || "");
  };

  const handleTriageSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRequest) return;
    setSubmittingTriage(true);

    try {
      await apiRequest(`/requests/${selectedRequest.id}/triage`, {
        method: "POST",
        body: JSON.stringify({
          triage_notes: triageNotes,
          priority: newPriority !== selectedRequest.priority ? newPriority : undefined,
          priority_change_reason: priorityChangeReason || undefined,
          duplicate_of_id: duplicateOfId || undefined,
        }),
      });

      setSelectedRequest(null);
      fetchRequests();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Triage failed");
    } finally {
      setSubmittingTriage(false);
    }
  };

  const openSchedule = (req: ServiceRequest) => {
    setScheduleModalReq(req);
    setSelectedTechId(technicians[0]?.id || "");
    setScheduleError(null);

    // Default visit window: tomorrow 09:00 to 11:00
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    tomorrow.setHours(9, 0, 0, 0);
    const end = new Date(tomorrow);
    end.setHours(11, 0, 0, 0);

    setVisitStart(tomorrow.toISOString().slice(0, 16));
    setVisitEnd(end.toISOString().slice(0, 16));
  };

  const handleScheduleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scheduleModalReq || !selectedTechId) return;
    setSubmittingSchedule(true);
    setScheduleError(null);

    try {
      await apiRequest("/assignments", {
        method: "POST",
        body: JSON.stringify({
          service_request_id: scheduleModalReq.id,
          technician_id: selectedTechId,
          start_at: new Date(visitStart).toISOString(),
          end_at: new Date(visitEnd).toISOString(),
        }),
      });

      setScheduleModalReq(null);
      fetchRequests();
    } catch (err: unknown) {
      if (err instanceof Error) {
        setScheduleError(err.message);
      } else {
        setScheduleError("Scheduling failed");
      }
    } finally {
      setSubmittingSchedule(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 px-6 py-4 flex flex-wrap justify-between items-center gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dispatcher Workstation</h1>
          <p className="text-sm text-slate-500">Triage requests, assign certified technicians, monitor SLA</p>
        </div>
        <div className="flex items-center gap-3">
          <Link
            href="/dispatcher/schedule"
            className="px-4 py-2 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 font-medium text-sm rounded-lg flex items-center gap-2 border border-indigo-200"
          >
            <Calendar className="w-4 h-4" /> Schedule Timeline
          </Link>
        </div>
      </header>

      {/* Main Container */}
      <div className="max-w-7xl w-full mx-auto p-6 flex-1">
        {/* Controls: Search & Tabs */}
        <div className="flex flex-col sm:flex-row justify-between items-center gap-4 mb-6">
          <div className="flex items-center gap-2 overflow-x-auto w-full sm:w-auto">
            {["ALL", "SUBMITTED", "TRIAGED", "SCHEDULED", "IN_PROGRESS", "COMPLETED"].map((tab) => (
              <button
                key={tab}
                onClick={() => setStatusTab(tab)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition ${
                  statusTab === tab
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
                }`}
              >
                {tab === "SUBMITTED" ? "Triage Queue (SUBMITTED)" : tab}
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
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search title or ID..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </form>
        </div>

        {/* Requests Table */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          {loading ? (
            <div className="p-12 text-center text-slate-400">Loading requests...</div>
          ) : requests.length === 0 ? (
            <div className="p-12 text-center text-slate-500">No requests found in this view.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 text-xs font-semibold uppercase">
                  <tr>
                    <th className="px-6 py-3">ID / Title</th>
                    <th className="px-6 py-3">Priority</th>
                    <th className="px-6 py-3">Status</th>
                    <th className="px-6 py-3">SLA Status</th>
                    <th className="px-6 py-3">Created</th>
                    <th className="px-6 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {requests.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50 transition">
                      <td className="px-6 py-4">
                        <div className="font-semibold text-slate-900 line-clamp-1">{r.title}</div>
                        <div className="text-xs text-slate-400">#{r.id.slice(0, 8)}</div>
                      </td>
                      <td className="px-6 py-4">
                        <span
                          className={`inline-block px-2 py-0.5 rounded text-xs font-semibold ${
                            r.priority === "HIGH"
                              ? "bg-red-100 text-red-700"
                              : r.priority === "NORMAL"
                              ? "bg-blue-100 text-blue-700"
                              : "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {r.priority}
                        </span>
                      </td>
                      <td className="px-6 py-4">
                        <span className="inline-block px-2.5 py-1 rounded-full text-xs font-medium bg-slate-100 text-slate-800">
                          {r.status}
                        </span>
                      </td>
                      <td className="px-6 py-4">
                        <span
                          className={`inline-flex items-center gap-1 text-xs font-medium ${
                            r.sla_status === "OVERDUE"
                              ? "text-red-600 font-bold"
                              : r.sla_status === "AT_RISK"
                              ? "text-amber-600"
                              : "text-emerald-600"
                          }`}
                        >
                          <Clock className="w-3.5 h-3.5" />
                          {r.sla_status}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-xs text-slate-500">
                        {new Date(r.created_at).toLocaleDateString()}
                      </td>
                      <td className="px-6 py-4 text-right space-x-2">
                        {r.status === "SUBMITTED" && (
                          <button
                            onClick={() => openTriage(r)}
                            className="px-3 py-1 bg-amber-600 hover:bg-amber-700 text-white rounded text-xs font-medium transition"
                          >
                            Triage
                          </button>
                        )}
                        {(r.status === "TRIAGED" || r.status === "REOPENED") && (
                          <button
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

      {/* Triage Modal (REQ-03) */}
      {selectedRequest && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl shadow-xl max-w-lg w-full p-6">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold text-slate-900">Triage Service Request</h2>
              <button onClick={() => setSelectedRequest(null)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleTriageSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-500 uppercase">Title</label>
                <p className="text-sm font-semibold text-slate-800">{selectedRequest.title}</p>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Change Priority</label>
                <select
                  value={newPriority}
                  onChange={(e) => setNewPriority(e.target.value as RequestPriority)}
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white"
                >
                  <option value="LOW">LOW</option>
                  <option value="NORMAL">NORMAL</option>
                  <option value="HIGH">HIGH</option>
                </select>
              </div>

              {newPriority !== selectedRequest.priority && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Priority Change Reason <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Server room chiller failure threatens outage"
                    value={priorityChangeReason}
                    onChange={(e) => setPriorityChangeReason(e.target.value)}
                    className="w-full px-3 py-2 border rounded-lg text-sm"
                  />
                </div>
              )}

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Mark Duplicate of Ticket ID (Optional)</label>
                <input
                  type="text"
                  placeholder="UUID of original request"
                  value={duplicateOfId}
                  onChange={(e) => setDuplicateOfId(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Triage Notes</label>
                <textarea
                  rows={3}
                  placeholder="Initial diagnosis, parts likely required..."
                  value={triageNotes}
                  onChange={(e) => setTriageNotes(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm"
                />
              </div>

              <div className="pt-4 border-t flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setSelectedRequest(null)}
                  className="px-4 py-2 border rounded-lg text-sm text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingTriage}
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium disabled:opacity-50"
                >
                  {submittingTriage ? "Saving..." : "Confirm Triage"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Scheduling Modal (SCHED-01..05) */}
      {scheduleModalReq && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl shadow-xl max-w-lg w-full p-6">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold text-slate-900">Schedule Technician Visit</h2>
              <button onClick={() => setScheduleModalReq(null)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>

            {scheduleError && (
              <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                <span>{scheduleError}</span>
              </div>
            )}

            <form onSubmit={handleScheduleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-500 uppercase">Request</label>
                <p className="text-sm font-semibold text-slate-800">{scheduleModalReq.title}</p>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Select Technician</label>
                <select
                  required
                  value={selectedTechId}
                  onChange={(e) => setSelectedTechId(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white"
                >
                  {technicians.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.full_name} ({t.email})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Visit Start Time (UTC/Local)</label>
                  <input
                    type="datetime-local"
                    required
                    value={visitStart}
                    onChange={(e) => setVisitStart(e.target.value)}
                    className="w-full px-3 py-2 border rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Visit End Time (&ge; 30 min)</label>
                  <input
                    type="datetime-local"
                    required
                    value={visitEnd}
                    onChange={(e) => setVisitEnd(e.target.value)}
                    className="w-full px-3 py-2 border rounded-lg text-sm"
                  />
                </div>
              </div>

              <div className="pt-4 border-t flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setScheduleModalReq(null)}
                  className="px-4 py-2 border rounded-lg text-sm text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingSchedule}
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

