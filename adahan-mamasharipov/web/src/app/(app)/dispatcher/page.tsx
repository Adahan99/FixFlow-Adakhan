"use client";

import Link from "next/link";
import { PriorityBadge, SlaBadge, StatusBadge } from "@/components/app/badges";
import { DateTime, Truncate } from "@/components/app/format-components";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, QueryBoundary, CardSkeleton } from "@/components/app/states";
import { KpiRow } from "@/components/dashboard/kpi-row";
import { useTodayVisits } from "@/components/dashboard/data";
import { useOrgQuery } from "@/components/providers";
import { Card, CardHeader } from "@/components/ui/card";
import { api } from "@/lib/api";
import type { Page, RequestSummary } from "@/lib/types";

function RequestQueue({ title, query, empty, href }: { title: string; query: Record<string, string>; empty: string; href: string }) {
  const result = useOrgQuery(["requests", "queue", query], (signal) =>
    api<Page<RequestSummary>>("/requests", { query: { ...query, page_size: 5 }, signal }),
  );
  return (
    <Card>
      <CardHeader
        title={title}
        action={
          <Link href={href} className="text-sm text-accent hover:underline">
            View all
          </Link>
        }
      />
      <QueryBoundary
        query={result}
        skeleton={<CardSkeleton lines={4} />}
        isEmpty={(d) => d.items.length === 0}
        empty={<EmptyState title={empty} />}
      >
        {(data) => (
          <ul className="divide-y divide-border">
            {data.items.map((r) => (
              <li key={r.id}>
                <Link href={`/dispatcher/requests/${r.id}`} className="block px-4 py-3 hover:bg-surface-muted">
                  <Truncate text={r.title} className="text-sm font-medium" />
                  <span className="mt-1 flex flex-wrap items-center gap-1.5">
                    <StatusBadge status={r.status} />
                    <PriorityBadge priority={r.priority} />
                    <SlaBadge sla={r.sla} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </QueryBoundary>
    </Card>
  );
}

function TodaysVisits() {
  const query = useTodayVisits();
  return (
    <Card>
      <CardHeader
        title="Today's visits"
        action={
          <Link href="/dispatcher/schedule" className="text-sm text-accent hover:underline">
            Schedule
          </Link>
        }
      />
      <QueryBoundary
        query={query}
        skeleton={<CardSkeleton lines={4} />}
        isEmpty={(d) => d.technicians.every((t) => t.assignments.length === 0)}
        empty={<EmptyState title="No visits today" />}
      >
        {(data) => (
          <ul className="divide-y divide-border">
            {data.technicians.flatMap((t) =>
              t.assignments
                .filter((a) => !["DECLINED", "CANCELED"].includes(a.status))
                .map((a) => (
                  <li key={a.id}>
                    <Link href={`/dispatcher/requests/${a.service_request_id}`} className="block px-4 py-3 hover:bg-surface-muted">
                      <Truncate text={a.request_title} className="text-sm font-medium" />
                      <span className="text-xs text-muted">
                        {t.full_name} · <DateTime value={a.start_at} />
                      </span>
                    </Link>
                  </li>
                )),
            )}
          </ul>
        )}
      </QueryBoundary>
    </Card>
  );
}

export default function DispatcherOverviewPage() {
  return (
    <>
      <PageHeader title="Overview" description="What needs attention right now." />
      <div className="space-y-6">
        <KpiRow filters={{}} />
        <div className="grid gap-6 lg:grid-cols-3">
          <RequestQueue title="Needs triage" query={{ status: "SUBMITTED", sort_by: "created_at", order: "asc" }} empty="Nothing waiting for triage" href="/dispatcher/requests?status=SUBMITTED" />
          <RequestQueue title="At risk" query={{ sla: "AT_RISK", sort_by: "sla_due_at", order: "asc" }} empty="No requests at risk" href="/dispatcher/requests?sla=AT_RISK" />
          <TodaysVisits />
        </div>
      </div>
    </>
  );
}
