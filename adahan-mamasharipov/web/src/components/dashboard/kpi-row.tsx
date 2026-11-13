"use client";

import { AlertTriangle, CalendarCheck, CheckCircle2, Gauge, Inbox } from "lucide-react";
import Link from "next/link";
import { ErrorState, Skeleton } from "@/components/app/states";
import { Card } from "@/components/ui/card";
import { useReports, useTodayVisits, type ReportFilters } from "@/components/dashboard/data";
import { cn } from "@/lib/utils";

function Kpi({
  label,
  value,
  hint,
  icon: Icon,
  href,
  tone,
  loading,
}: {
  label: string;
  value: string;
  hint?: string;
  icon: React.ComponentType<{ className?: string }>;
  href?: string;
  tone?: "danger";
  loading?: boolean;
}) {
  const body = (
    <Card className={cn("h-full p-4", href && "hover:bg-surface-muted")}>
      <div className="flex items-center justify-between text-sm text-muted">
        <span>{label}</span>
        <Icon className="size-4" aria-hidden />
      </div>
      {loading ? (
        <Skeleton className="mt-2 h-8 w-16" />
      ) : (
        <p className={cn("num mt-1 text-3xl font-semibold", tone === "danger" && value !== "0" && "text-danger")}>{value}</p>
      )}
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
    </Card>
  );
  return href ? (
    <Link href={href} className="block">
      {body}
    </Link>
  ) : (
    body
  );
}

/** Open, Overdue, Today's visits, Completed, Utilization - all from the reports API (REPORT-01). */
export function KpiRow({ filters }: { filters: ReportFilters }) {
  const { summary, utilization } = useReports(filters);
  const today = useTodayVisits();
  if (summary.isError) return <Card><ErrorState error={summary.error} onRetry={() => void summary.refetch()} /></Card>;
  const s = summary.data;
  const todays = today.data?.technicians.reduce(
    (n, t) => n + t.assignments.filter((a) => !["DECLINED", "CANCELED"].includes(a.status)).length,
    0,
  );
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-5" aria-label="Key figures">
      <Kpi label="Open" value={String(s?.open_now ?? 0)} icon={Inbox} href="/dispatcher/requests" loading={summary.isPending} />
      <Kpi
        label="Overdue"
        value={String(s?.overdue_now ?? 0)}
        icon={AlertTriangle}
        tone="danger"
        href="/dispatcher/overdue"
        loading={summary.isPending}
      />
      <Kpi label="Today's visits" value={String(todays ?? 0)} icon={CalendarCheck} href="/dispatcher/schedule" loading={today.isPending} />
      <Kpi label="Completed" value={String(s?.completions ?? 0)} hint="in the selected period" icon={CheckCircle2} loading={summary.isPending} />
      <Kpi
        label="Utilization"
        value={`${(utilization.data?.utilization_percent ?? 0).toFixed(1)}%`}
        hint="scheduled / available time"
        icon={Gauge}
        loading={utilization.isPending}
      />
    </div>
  );
}
