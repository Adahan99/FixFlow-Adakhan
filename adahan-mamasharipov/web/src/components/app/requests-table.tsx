"use client";

import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { PriorityBadge, SlaBadge, STATUS_META, StatusBadge } from "@/components/app/badges";
import { DataTable, type Column } from "@/components/app/data-table";
import { FilterBar, type FilterDef } from "@/components/app/filter-bar";
import { DateTime, Truncate } from "@/components/app/format-components";
import { EmptyState, QueryBoundary } from "@/components/app/states";
import { useOrgQuery, useSession } from "@/components/providers";
import { Card } from "@/components/ui/card";
import { useUrlParams } from "@/hooks/use-url-params";
import { api } from "@/lib/api";
import { requestHref } from "@/lib/nav";
import { useCategories, useProperties, useTechnicians } from "@/lib/queries";
import type { Page, RequestStatus, RequestSummary } from "@/lib/types";

const SORTABLE = new Set(["created_at", "priority", "sla_due_at"]);
const FILTER_KEYS = ["status", "priority", "category_id", "technician_id", "property_id", "sla"];

const STATUS_OPTIONS = (Object.keys(STATUS_META) as RequestStatus[]).map((s) => ({
  value: s,
  label: STATUS_META[s].label,
}));

/** Requests list with server-side search, filters, sorting and pagination; all state in the URL. */
export function RequestsTable({
  variant,
  preset,
  emptyAction,
  overdue = false,
  pageSize = 20,
}: {
  variant: "customer" | "staff";
  /** Fixed server-side filters (e.g. status=SUBMITTED for the triage queue). */
  preset?: Record<string, string>;
  emptyAction?: React.ReactNode;
  /** Use the overdue queue endpoint (sorted by lateness, SLA-06) instead of the general list. */
  overdue?: boolean;
  pageSize?: number;
}) {
  const { role } = useSession();
  const router = useRouter();
  const { get, set } = useUrlParams();
  const categories = useCategories();
  const properties = useProperties();
  const technicians = useTechnicians(false, variant === "staff"); // customers cannot list technicians

  const params = {
    q: get("q"),
    ...Object.fromEntries(FILTER_KEYS.map((k) => [k, get(k)])),
    sort_by: SORTABLE.has(get("sort_by")) ? get("sort_by") : "created_at",
    order: get("order") === "asc" ? "asc" : "desc",
    page: Math.max(1, Number(get("page")) || 1),
    ...preset,
  };

  const query = useOrgQuery(["requests", variant, overdue, params], (signal) =>
    overdue
      ? api<Page<RequestSummary>>("/requests/overdue", { query: { page: params.page, page_size: pageSize }, signal })
      : api<Page<RequestSummary>>("/requests", { query: { ...params, page_size: pageSize }, signal }),
  );

  const filters = useMemo<FilterDef[]>(() => {
    const list: FilterDef[] = [
      { key: "status", label: "Status", options: STATUS_OPTIONS },
      {
        key: "priority",
        label: "Priority",
        options: [
          { value: "HIGH", label: "High" },
          { value: "NORMAL", label: "Normal" },
          { value: "LOW", label: "Low" },
        ],
      },
      {
        key: "category_id",
        label: "Category",
        options: (categories.data?.items ?? []).map((c) => ({ value: c.id, label: c.name })),
      },
      {
        key: "property_id",
        label: "Property",
        options: (properties.data?.items ?? []).map((p) => ({ value: p.id, label: p.name })),
      },
    ];
    if (variant === "staff") {
      list.push(
        {
          key: "technician_id",
          label: "Technician",
          options: (technicians.data?.items ?? []).map((t) => ({ value: t.id, label: t.full_name })),
        },
        {
          key: "sla",
          label: "SLA",
          options: [
            { value: "ON_TRACK", label: "On track" },
            { value: "AT_RISK", label: "At risk" },
            { value: "OVERDUE", label: "Overdue" },
            { value: "PAUSED", label: "Paused" },
            { value: "MET", label: "Met" },
            { value: "BREACHED", label: "Breached" },
          ],
        },
      );
    }
    return preset ? list.filter((f) => !(f.key in preset)) : list;
  }, [categories.data, properties.data, technicians.data, variant, preset]);

  const columns = useMemo<Column<RequestSummary>[]>(() => {
    const cols: Column<RequestSummary>[] = [
      {
        id: "title",
        header: "Request",
        cell: ({ row }) => (
          <div className="min-w-0">
            <Truncate text={row.original.title} className="font-medium" />
            <span className="num block truncate text-xs text-muted">#{row.original.id.slice(0, 8)}</span>
          </div>
        ),
      },
      { id: "status", header: "Status", cell: ({ row }) => <StatusBadge status={row.original.status} /> },
      {
        id: "priority",
        header: "Priority",
        sortKey: "priority",
        cell: ({ row }) => <PriorityBadge priority={row.original.priority} />,
      },
      {
        id: "location",
        header: "Property",
        cell: ({ row }) => <Truncate text={`${row.original.property_name} · ${row.original.property_address}`} />,
      },
    ];
    if (variant === "staff") {
      // SLA is an internal measure (SLA-04): customers see status, not deadlines.
      cols.splice(3, 0, { id: "sla", header: "SLA", sortKey: "sla_due_at", cell: ({ row }) => <SlaBadge sla={row.original.sla} /> });
      cols.push({
        id: "tech",
        header: "Technician",
        cell: ({ row }) => (row.original.technician_name ? <Truncate text={row.original.technician_name} /> : <span className="text-muted">Unassigned</span>),
      });
    }
    cols.push({
      id: "created",
      header: "Created",
      sortKey: "created_at",
      cell: ({ row }) => <DateTime value={row.original.created_at} />,
    });
    return cols;
  }, [variant]);

  const hasFilters = Boolean(params.q || FILTER_KEYS.some((k) => get(k)));

  return (
    <div className="space-y-4">
      {!overdue && (
        <FilterBar
          filters={filters}
          searchPlaceholder={variant === "staff" ? "Search by ID, title or address" : "Search your requests"}
        />
      )}
      <Card className="overflow-hidden">
        <QueryBoundary
          query={query}
          isEmpty={(d) => d.items.length === 0}
          empty={
            <EmptyState
              title={overdue ? "Nothing is overdue" : hasFilters ? "No requests match these filters" : "No requests yet"}
              description={hasFilters ? "Try removing a filter or searching for something else." : undefined}
              action={hasFilters ? undefined : emptyAction}
            />
          }
        >
          {(data) => (
            <DataTable
              data={data.items}
              columns={columns}
              total={data.total}
              page={data.page}
              pageSize={data.page_size}
              getRowId={(r) => r.id}
              fetching={query.isFetching}
              onPageChange={(page) => set({ page })}
              sort={overdue ? undefined : { field: params.sort_by, order: params.order as "asc" | "desc" }}
              onSortChange={overdue ? undefined : (s) => set({ sort_by: s.field, order: s.order })}
              onRowClick={(r) => router.push(requestHref(role, r.id))}
              rowLabel={(r) => `Open request ${r.title}`}
            />
          )}
        </QueryBoundary>
      </Card>
    </div>
  );
}
