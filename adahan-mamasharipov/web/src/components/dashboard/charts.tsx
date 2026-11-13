"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState } from "@/components/app/states";
import type { DailyReport, DistributionReport, UtilizationReport } from "@/lib/types";

const AXIS = { fontSize: 12, fill: "var(--muted-foreground)" };
const GRID = "var(--border)";

function ChartTooltip({
  active,
  payload,
  label,
  unit,
}: {
  active?: boolean;
  payload?: { name?: string; value?: number; color?: string }[];
  label?: string;
  unit: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-[6px] border border-border bg-surface px-3 py-2 text-xs shadow-md">
      <p className="mb-1 font-medium">{label}</p>
      {payload.map((p) => (
        <p key={p.name} className="num flex items-center gap-2">
          <span className="size-2 rounded-full" style={{ background: p.color }} aria-hidden />
          {p.name}: {p.value} {unit}
        </p>
      ))}
    </div>
  );
}

const shortDate = (iso: string) => {
  const d = new Date(`${iso}T00:00:00Z`);
  return `${String(d.getUTCDate()).padStart(2, "0")} ${d.toLocaleString("en-GB", { month: "short", timeZone: "UTC" })}`;
};

/** "New vs Completed" per local day, zero-filled by the API (REPORT-02). */
export function DailyChart({ report }: { report: DailyReport }) {
  const total = report.days.reduce((n, d) => n + d.created + d.completed, 0);
  if (total === 0) return <EmptyState title="No requests in this period" description="Created and completed requests will appear here." />;
  const data = report.days.map((d) => ({ ...d, label: shortDate(d.date) }));
  return (
    <figure aria-label="New versus completed requests per day">
      <div className="h-72 w-full">
        <ResponsiveContainer>
          <BarChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} interval="preserveStartEnd" />
            <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} />
            <Tooltip content={<ChartTooltip unit="requests" />} cursor={{ fill: "var(--surface-muted)" }} />
            <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="created" name="New" fill="var(--chart-1)" radius={[3, 3, 0, 0]} />
            <Bar dataKey="completed" name="Completed" fill="var(--chart-3)" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

export function DistributionChart({ report }: { report: DistributionReport }) {
  if (report.buckets.every((b) => b.count === 0)) return <EmptyState title="No requests in this period" />;
  const height = Math.max(160, report.buckets.length * 40 + 40);
  return (
    <figure aria-label={`Requests by ${report.by}`}>
      <div style={{ height }} className="w-full">
        <ResponsiveContainer>
          <BarChart data={report.buckets} layout="vertical" margin={{ top: 0, right: 16, left: 8, bottom: 0 }}>
            <CartesianGrid stroke={GRID} horizontal={false} />
            <XAxis type="number" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} allowDecimals={false} />
            <YAxis type="category" dataKey="label" tick={AXIS} tickLine={false} axisLine={false} width={110} />
            <Tooltip content={<ChartTooltip unit="requests" />} cursor={{ fill: "var(--surface-muted)" }} />
            <Bar dataKey="count" name="Requests" fill="var(--chart-1)" radius={[0, 3, 3, 0]} barSize={18} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

export function UtilizationChart({ report }: { report: UtilizationReport }) {
  if (report.technicians.length === 0) return <EmptyState title="No active technicians" />;
  const data = report.technicians.map((t) => ({ name: t.full_name, percent: t.utilization_percent }));
  return (
    <figure aria-label="Utilization per technician">
      <div style={{ height: Math.max(160, data.length * 40 + 40) }} className="w-full">
        <ResponsiveContainer>
          <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, left: 8, bottom: 0 }}>
            <CartesianGrid stroke={GRID} horizontal={false} />
            <XAxis type="number" domain={[0, 100]} unit="%" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} />
            <YAxis type="category" dataKey="name" tick={AXIS} tickLine={false} axisLine={false} width={110} />
            <Tooltip content={<ChartTooltip unit="%" />} cursor={{ fill: "var(--surface-muted)" }} />
            <Bar dataKey="percent" name="Utilization" fill="var(--chart-4)" radius={[0, 3, 3, 0]} barSize={18} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
