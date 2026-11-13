"use client";

import { AlertTriangle, ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useMemo } from "react";
import { PageHeader } from "@/components/app/page-header";
import { QueryBoundary, EmptyState, TableSkeleton } from "@/components/app/states";
import { useOrgQuery, useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { Tip } from "@/components/ui/tooltip";
import { useUrlParams } from "@/hooks/use-url-params";
import { api } from "@/lib/api";
import { formatTime, zonedDate } from "@/lib/format";
import { useTechnicians } from "@/lib/queries";
import { addDays, blockPosition, overlapsDay } from "@/lib/schedule";
import type { Timeline, TimelineAssignment, TimelineTechnician } from "@/lib/types";
import { cn } from "@/lib/utils";

const FROM_MIN = 6 * 60;
const TO_MIN = 21 * 60;
const HOURS = Array.from({ length: (TO_MIN - FROM_MIN) / 60 + 1 }, (_, i) => FROM_MIN / 60 + i);

const BLOCK: Record<string, string> = {
  SCHEDULED: "bg-info-soft text-info border-info/40",
  ACCEPTED: "bg-info-soft text-info border-info/40",
  IN_PROGRESS: "bg-accent-soft text-accent border-accent/40",
  BLOCKED: "bg-warning-soft text-warning border-warning/40",
  COMPLETED: "bg-success-soft text-success border-success/40",
  DECLINED: "bg-neutral-soft text-muted border-border",
  CANCELED: "bg-neutral-soft text-muted border-border",
};

function label(a: TimelineAssignment, tz: string) {
  return `${formatTime(a.start_at, tz)}–${formatTime(a.end_at, tz)} · ${a.request_title}`;
}

function Block({ a, tz, style }: { a: TimelineAssignment; tz: string; style?: React.CSSProperties }) {
  const conflict = a.issues.length > 0;
  return (
    <Tip label={`${label(a, tz)} (${a.status.toLowerCase().replace("_", " ")})${conflict ? ` — ${a.issues.join("; ")}` : ""}`}>
      <Link
        href={`/dispatcher/requests/${a.service_request_id}`}
        style={style}
        className={cn(
          "flex min-w-0 items-center gap-1 overflow-hidden whitespace-nowrap rounded-[4px] border px-1.5 text-xs",
          BLOCK[a.status] ?? BLOCK.SCHEDULED,
          conflict && "outline outline-2 outline-danger",
        )}
      >
        {conflict && <AlertTriangle className="size-3 shrink-0 text-danger" aria-label="Conflict" />}
        <span className="truncate">{a.request_title}</span>
      </Link>
    </Tip>
  );
}

function DayRow({ tech, date, tz }: { tech: TimelineTechnician; date: string; tz: string }) {
  const span = TO_MIN - FROM_MIN;
  return (
    <div className="relative h-14 border-b border-border">
      {/* Outside availability the row is hatched; working windows stay plain. */}
      <div className="hatch absolute inset-0 opacity-70" aria-hidden />
      {tech.availability.map((w, i) => {
        const pos = blockPosition(w.start_at, w.end_at, tz, date, FROM_MIN, TO_MIN);
        return pos && <div key={i} className="absolute inset-y-0 bg-surface" style={{ left: `${pos.left}%`, width: `${pos.width}%` }} aria-hidden />;
      })}
      {HOURS.slice(1, -1).map((h) => (
        <div key={h} className="absolute inset-y-0 border-l border-border/60" style={{ left: `${((h * 60 - FROM_MIN) / span) * 100}%` }} aria-hidden />
      ))}
      {tech.time_off.map((t) => {
        const pos = blockPosition(t.start_at, t.end_at, tz, date, FROM_MIN, TO_MIN);
        return (
          pos && (
            <Tip key={t.id} label={`Time off${t.reason ? `: ${t.reason}` : ""}`}>
              <div
                className="hatch absolute inset-y-1 grid place-items-center overflow-hidden rounded-[4px] border border-border-strong bg-neutral-soft text-xs text-muted"
                style={{ left: `${pos.left}%`, width: `${pos.width}%` }}
              >
                <span className="truncate px-1">Time off</span>
              </div>
            </Tip>
          )
        );
      })}
      {tech.assignments.map((a) => {
        const pos = blockPosition(a.start_at, a.end_at, tz, date, FROM_MIN, TO_MIN);
        return pos && <Block key={a.id} a={a} tz={tz} style={{ position: "absolute", top: 8, bottom: 8, left: `${pos.left}%`, width: `${pos.width}%` }} />;
      })}
    </div>
  );
}

function DayGrid({ data, date }: { data: Timeline; date: string }) {
  const tz = data.timezone;
  return (
    <div className="overflow-x-auto">
      <div className="min-w-[860px]">
        <div className="grid grid-cols-[180px_1fr]">
          <div className="sticky left-0 z-10 border-b border-border bg-surface-muted px-3 py-2 text-xs font-medium uppercase tracking-wide text-muted">Technician</div>
          <div className="relative h-9 border-b border-border bg-surface-muted">
            {HOURS.map((h) => (
              <span
                key={h}
                className={cn("num absolute top-2 text-xs text-muted", h === HOURS[0] ? "" : h === HOURS[HOURS.length - 1] ? "-translate-x-full" : "-translate-x-1/2")}
                style={{ left: `${((h * 60 - FROM_MIN) / (TO_MIN - FROM_MIN)) * 100}%` }}
              >
                {String(h).padStart(2, "0")}:00
              </span>
            ))}
          </div>
          {data.technicians.map((t) => (
            <div key={t.technician_profile_id} className="contents">
              <div className="sticky left-0 z-10 flex h-14 flex-col justify-center border-b border-border bg-surface px-3">
                <span className="truncate text-sm font-medium">{t.full_name}</span>
                <span className="num text-xs text-muted">{t.utilization_percent == null ? "—" : `${t.utilization_percent.toFixed(0)}% booked`}</span>
              </div>
              <DayRow tech={t} date={date} tz={tz} />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function WeekGrid({ data, from }: { data: Timeline; from: string }) {
  const tz = data.timezone;
  const days = Array.from({ length: 7 }, (_, i) => addDays(from, i));
  return (
    <div className="overflow-x-auto">
      <div className="min-w-[980px]">
        <div className="grid grid-cols-[160px_repeat(7,minmax(0,1fr))]">
          <div className="border-b border-border bg-surface-muted px-3 py-2 text-xs font-medium uppercase tracking-wide text-muted">Technician</div>
          {days.map((d) => (
            <div key={d} className="num border-b border-l border-border bg-surface-muted px-2 py-2 text-xs font-medium text-muted">
              {new Date(`${d}T00:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", day: "2-digit", month: "short", timeZone: "UTC" })}
            </div>
          ))}
          {data.technicians.map((t) => (
            <div key={t.technician_profile_id} className="contents">
              <div className="border-b border-border px-3 py-2">
                <span className="block truncate text-sm font-medium">{t.full_name}</span>
              </div>
              {days.map((d) => {
                const items = t.assignments.filter((a) => overlapsDay(a.start_at, a.end_at, tz, d));
                const off = t.time_off.some((o) => overlapsDay(o.start_at, o.end_at, tz, d));
                return (
                  <div key={d} className={cn("min-h-16 space-y-1 border-b border-l border-border p-1", off && "hatch bg-neutral-soft")}>
                    {off && <span className="block text-xs text-muted">Time off</span>}
                    {items.map((a) => (
                      <Block key={a.id} a={a} tz={tz} />
                    ))}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function SchedulePage() {
  const { timezone } = useSession();
  const { get, set } = useUrlParams();
  const today = zonedDate(new Date(), timezone);
  const view = get("view") === "week" ? "week" : "day";
  const date = /^\d{4}-\d{2}-\d{2}$/.test(get("date")) ? get("date") : today;
  const technician = get("technician");
  const technicians = useTechnicians(false);

  const query = useOrgQuery(["schedule", view, date, technician], (signal) =>
    api<Timeline>("/schedule", {
      query: { from_date: date, days: view === "week" ? 7 : 1, technician_profile_id: technician || undefined },
      signal,
    }),
  );
  const step = view === "week" ? 7 : 1;
  const title = useMemo(
    () =>
      view === "week"
        ? `${date} – ${addDays(date, 6)}`
        : new Date(`${date}T00:00:00Z`).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }),
    [view, date],
  );

  return (
    <>
      <PageHeader title="Schedule" description={`Technicians by time, in ${timezone}. Hatched areas are unavailable or on time off.`} />
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
          <Button size="icon" aria-label="Previous" onClick={() => set({ date: addDays(date, -step) })}>
            <ChevronLeft className="size-4" aria-hidden />
          </Button>
          <Button size="icon" aria-label="Next" onClick={() => set({ date: addDays(date, step) })}>
            <ChevronRight className="size-4" aria-hidden />
          </Button>
          <Button onClick={() => set({ date: today })}>Today</Button>
          <h2 className="num min-w-0 flex-1 truncate px-2 text-sm font-semibold">{title}</h2>
          <div className="w-44">
            <Select aria-label="Technician" value={technician} onChange={(e) => set({ technician: e.target.value })}>
              <option value="">All technicians</option>
              {technicians.data?.items.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.full_name}
                </option>
              ))}
            </Select>
          </div>
          <div role="radiogroup" aria-label="View" className="inline-flex rounded-[6px] border border-border-strong p-0.5">
            {(["day", "week"] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="radio"
                aria-checked={view === v}
                onClick={() => set({ view: v })}
                className={cn("rounded-[4px] px-3 py-1 text-sm", view === v ? "bg-accent text-accent-foreground" : "text-muted hover:text-foreground")}
              >
                {v === "day" ? "Day" : "Week"}
              </button>
            ))}
          </div>
        </div>
        <QueryBoundary
          query={query}
          skeleton={<TableSkeleton rows={5} />}
          isEmpty={(d) => d.technicians.length === 0}
          empty={<EmptyState title="No technicians to show" description="Add technicians in Administration → Technicians." />}
        >
          {(data) => (view === "day" ? <DayGrid data={data} date={date} /> : <WeekGrid data={data} from={date} />)}
        </QueryBoundary>
      </Card>
    </>
  );
}
