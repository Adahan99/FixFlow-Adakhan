"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Calendar, ChevronLeft, ChevronRight, Clock, User } from "lucide-react";
import { apiRequest } from "@/lib/api";

interface AssignmentItem {
  id: string;
  technician_id: string;
  service_request_id: string;
  start_at: string;
  end_at: string;
  status: string;
}

export default function DispatcherSchedulePage() {
  const [viewMode, setViewMode] = useState<"day" | "week">("day");
  const [currentDate, setCurrentDate] = useState<Date>(new Date());
  const [assignments, setAssignments] = useState<AssignmentItem[]>([]);
  const [loading, setLoading] = useState(true);

  // Demo technicians list
  const technicians = [
    { id: "dddddddd-dddd-dddd-dddd-dddddddddddd", name: "Tom Technician", skills: ["HVAC", "Electrical"] },
    { id: "eeeeeeee-1111-2222-3333-444444444444", name: "Sarah Specialist", skills: ["Plumbing", "Controls"] },
  ];

  const hours = [9, 10, 11, 12, 13, 14, 15, 16, 17, 18];

  const fetchAssignments = () => {
    setLoading(true);
    apiRequest<AssignmentItem[]>("/assignments")
      .then((data) => setAssignments(data || []))
      .catch((err) => console.error("Failed to load assignments", err))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- legacy screen, rebuilt in the web phase
    fetchAssignments();
  }, [currentDate]);

  const shiftDay = (days: number) => {
    const next = new Date(currentDate);
    next.setDate(next.getDate() + days);
    setCurrentDate(next);
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 px-6 py-4 flex flex-wrap justify-between items-center gap-4">
        <div className="flex items-center gap-4">
          <Link
            href="/dispatcher"
            className="p-2 text-slate-500 hover:text-slate-800 rounded-lg border border-slate-200"
          >
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Technician Schedule Timeline</h1>
            <p className="text-xs text-slate-500">Monitor technician dispatch intervals and workload (SCHED-07)</p>
          </div>
        </div>

        {/* Date Navigator */}
        <div className="flex items-center gap-3">
          <div className="flex items-center bg-white border border-slate-200 rounded-lg shadow-sm">
            <button
              onClick={() => shiftDay(-1)}
              className="p-2 hover:bg-slate-100 text-slate-600 rounded-l-lg"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="px-4 text-xs font-semibold text-slate-700 min-w-36 text-center">
              {currentDate.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" })}
            </span>
            <button
              onClick={() => shiftDay(1)}
              className="p-2 hover:bg-slate-100 text-slate-600 rounded-r-lg"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          <div className="flex bg-slate-100 p-1 rounded-lg border border-slate-200">
            <button
              onClick={() => setViewMode("day")}
              className={`px-3 py-1 rounded-md text-xs font-semibold transition ${
                viewMode === "day" ? "bg-white shadow-sm text-slate-800" : "text-slate-500"
              }`}
            >
              Day
            </button>
            <button
              onClick={() => setViewMode("week")}
              className={`px-3 py-1 rounded-md text-xs font-semibold transition ${
                viewMode === "week" ? "bg-white shadow-sm text-slate-800" : "text-slate-500"
              }`}
            >
              Week
            </button>
          </div>
        </div>
      </header>

      {/* Main Grid View */}
      <div className="flex-1 max-w-7xl w-full mx-auto p-6">
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
          {/* Technicians Header Columns */}
          <div className="grid grid-cols-[80px_repeat(2,1fr)] border-b border-slate-200 bg-slate-50">
            <div className="p-3 text-center text-xs font-bold text-slate-400 border-r border-slate-200">
              TIME
            </div>
            {technicians.map((t) => (
              <div key={t.id} className="p-3 border-r last:border-r-0 border-slate-200">
                <div className="font-semibold text-sm text-slate-900 flex items-center gap-1.5">
                  <User className="w-4 h-4 text-indigo-600" />
                  <span>{t.name}</span>
                </div>
                <div className="text-[11px] text-slate-500 mt-0.5">
                  Skills: {t.skills.join(", ")}
                </div>
              </div>
            ))}
          </div>

          {/* Time Slots Rows (09:00 - 18:00) */}
          <div className="divide-y divide-slate-100">
            {hours.map((hour) => (
              <div key={hour} className="grid grid-cols-[80px_repeat(2,1fr)] min-h-16">
                <div className="p-2 text-center text-xs font-medium text-slate-400 border-r border-slate-200 bg-slate-50 flex items-center justify-center">
                  {hour.toString().padStart(2, "0")}:00
                </div>

                {technicians.map((t) => {
                  // Check if this technician has an assignment in this hour slot
                  const matchingAssignment = assignments.find((a) => {
                    if (a.technician_id !== t.id) return false;
                    const aStart = new Date(a.start_at).getHours();
                    return aStart === hour;
                  });

                  return (
                    <div
                      key={t.id}
                      className="p-1.5 border-r last:border-r-0 border-slate-100 hover:bg-slate-50/50 transition relative"
                    >
                      {matchingAssignment ? (
                        <div className="h-full w-full bg-indigo-50 border border-indigo-200 rounded-lg p-2 flex flex-col justify-between shadow-xs">
                          <div className="flex justify-between items-start">
                            <span className="text-xs font-bold text-indigo-900 line-clamp-1">
                              Task #{matchingAssignment.service_request_id.slice(0, 8)}
                            </span>
                            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-indigo-600 text-white">
                              {matchingAssignment.status}
                            </span>
                          </div>
                          <div className="text-[11px] text-indigo-700 flex items-center gap-1 mt-1">
                            <Clock className="w-3 h-3" />
                            <span>
                              {new Date(matchingAssignment.start_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                              {" - "}
                              {new Date(matchingAssignment.end_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                            </span>
                          </div>
                        </div>
                      ) : (
                        <div className="h-full w-full flex items-center justify-center text-[11px] text-slate-300">
                          Available
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

