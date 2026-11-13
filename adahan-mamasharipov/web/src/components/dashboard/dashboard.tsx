"use client";

import { Info } from "lucide-react";
import { useMemo } from "react";
import { Money } from "@/components/app/format-components";
import { QueryBoundary } from "@/components/app/states";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { DailyChart, DistributionChart, UtilizationChart } from "@/components/dashboard/charts";
import { useDaily, useDistribution, useFinancials, useReports, type ReportFilters } from "@/components/dashboard/data";
import { KpiRow } from "@/components/dashboard/kpi-row";
import { useSession } from "@/components/providers";
import { useUrlParams } from "@/hooks/use-url-params";
import { zonedDate } from "@/lib/format";
import { useCategories, useTechnicians } from "@/lib/queries";
import { Button } from "@/components/ui/button";

/** Dashboard on the phase-6 reports API: KPIs, charts and money, all filterable by URL state. */
export function Dashboard() {
  const { timezone } = useSession();
  const { get, set, clear } = useUrlParams();
  const categories = useCategories();
  const technicians = useTechnicians(false);

  const filters = useMemo<ReportFilters>(
    () => ({
      date_from: get("date_from") || undefined,
      date_to: get("date_to") || undefined,
      category_id: get("category_id") || undefined,
      technician_id: get("technician_id") || undefined,
    }),
    [get],
  );
  const today = zonedDate(new Date(), timezone);
  const { utilization } = useReports(filters);
  const daily = useDaily(filters, 14);
  const byPriority = useDistribution(filters, "priority");
  const byCategory = useDistribution(filters, "category");
  const money = useFinancials(filters);
  const filtered = Boolean(filters.date_from || filters.date_to || filters.category_id || filters.technician_id);

  return (
    <div className="min-w-0 space-y-6">
      <Card>
        <CardBody className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col text-xs text-muted">
            From
            <Input type="date" max={today} value={get("date_from")} onChange={(e) => set({ date_from: e.target.value })} className="mt-1 w-40" />
          </label>
          <label className="flex flex-col text-xs text-muted">
            To
            <Input type="date" max={today} value={get("date_to")} onChange={(e) => set({ date_to: e.target.value })} className="mt-1 w-40" />
          </label>
          <label className="flex flex-col text-xs text-muted">
            Category
            <Select value={get("category_id")} onChange={(e) => set({ category_id: e.target.value })} className="mt-1 w-44">
              <option value="">All categories</option>
              {categories.data?.items.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </label>
          <label className="flex flex-col text-xs text-muted">
            Technician
            <Select value={get("technician_id")} onChange={(e) => set({ technician_id: e.target.value })} className="mt-1 w-44">
              <option value="">All technicians</option>
              {technicians.data?.items.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.full_name}
                </option>
              ))}
            </Select>
          </label>
          {filtered && (
            <Button variant="link" size="sm" onClick={() => clear(["date_from", "date_to", "category_id", "technician_id"])}>
              Clear all
            </Button>
          )}
          <p className="num ml-auto text-xs text-muted">
            Period defaults to the last 30 days ({timezone}); the daily chart ends at the &quot;To&quot; date.
          </p>
        </CardBody>
      </Card>

      <KpiRow filters={filters} />

      <div className="grid min-w-0 gap-6 xl:grid-cols-2 [&>*]:min-w-0 [&>*]:overflow-hidden">
        <Card>
          <CardHeader title="New vs Completed, last 14 days" />
          <CardBody>
            <QueryBoundary query={daily}>{(d) => <DailyChart report={d} />}</QueryBoundary>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Requests by priority" />
          <CardBody>
            <QueryBoundary query={byPriority}>{(d) => <DistributionChart report={d} />}</QueryBoundary>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Requests by category" />
          <CardBody>
            <QueryBoundary query={byCategory}>{(d) => <DistributionChart report={d} />}</QueryBoundary>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Technician utilization" />
          <CardBody className="space-y-3">
            <QueryBoundary query={utilization}>
              {(u) => (
                <>
                  <UtilizationChart report={u} />
                  <p className="flex items-start gap-1.5 text-xs text-muted">
                    <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                    <span>
                      <span className="num font-medium text-foreground">
                        {u.scheduled_minutes} / {u.available_minutes} min = {u.utilization_percent.toFixed(1)}%.
                      </span>{" "}
                      {u.method}
                    </span>
                  </p>
                </>
              )}
            </QueryBoundary>
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader title="Estimates and materials" />
        <CardBody>
          <QueryBoundary query={money}>
            {(m) => (
              <dl className="num grid gap-4 sm:grid-cols-3">
                <div>
                  <dt className="text-sm text-muted">Approved estimates ({m.approved_estimates_count})</dt>
                  <dd className="text-xl font-semibold">
                    <Money tyiyn={m.approved_estimates_total_tyiyn} currency={m.currency} />
                  </dd>
                  <dd className="text-xs text-muted">
                    labor <Money tyiyn={m.approved_labor_total_tyiyn} currency={m.currency} /> · materials{" "}
                    <Money tyiyn={m.approved_materials_total_tyiyn} currency={m.currency} />
                  </dd>
                </div>
                <div>
                  <dt className="text-sm text-muted">Materials used ({m.materials_used_count} entries)</dt>
                  <dd className="text-xl font-semibold">
                    <Money tyiyn={m.materials_used_cost_tyiyn} currency={m.currency} />
                  </dd>
                </div>
                <p className="self-end text-xs text-muted">
                  These are approved estimate amounts and the cost of materials used. They are not revenue.
                </p>
              </dl>
            )}
          </QueryBoundary>
        </CardBody>
      </Card>
    </div>
  );
}
