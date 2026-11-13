"use client";

import { ChevronDown, ChevronRight } from "lucide-react";
import { Fragment, useState } from "react";
import { DateTime } from "@/components/app/format-components";
import { FilterBar } from "@/components/app/filter-bar";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, QueryBoundary } from "@/components/app/states";
import { useOrgQuery } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useUrlParams } from "@/hooks/use-url-params";
import { api } from "@/lib/api";
import type { AuditEventOut, MemberOut, Page } from "@/lib/types";

function Json({ label, value }: { label: string; value: unknown }) {
  return (
    <div className="min-w-0">
      <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">{label}</p>
      <pre className="max-h-64 overflow-auto rounded-[6px] bg-surface-muted p-2 text-xs">{value ? JSON.stringify(value, null, 2) : "—"}</pre>
    </div>
  );
}

export default function AuditPage() {
  const { get, set } = useUrlParams();
  const page = Math.max(1, Number(get("page")) || 1);
  const params = { action: get("q"), entity_type: get("entity_type"), actor_id: get("actor_id"), date_from: get("date_from"), date_to: get("date_to") };
  const [open, setOpen] = useState<string | null>(null);
  const members = useOrgQuery(["members", "all"], () => api<Page<MemberOut>>("/members", { query: { page_size: 100 } }));
  const query = useOrgQuery(["audit", params, page], (signal) => api<Page<AuditEventOut>>("/audit", { query: { ...params, page, page_size: 25 }, signal }));
  const actors = new Map(members.data?.items.map((m) => [m.user_id, m.full_name]));
  const lastPage = query.data ? Math.max(1, Math.ceil(query.data.total / query.data.page_size)) : 1;

  return (
    <>
      <PageHeader title="Audit log" description="Append-only record of who changed what. Open a row to see before and after." />
      <div className="space-y-4">
        <FilterBar
          searchPlaceholder="Action, e.g. REQUEST_CREATED"
          filters={[
            { key: "entity_type", label: "Entity", options: ["ServiceRequest", "Estimate", "Assignment", "OrganizationMembership", "MaintenancePlan", "InventoryItem"].map((v) => ({ value: v, label: v })) },
            { key: "actor_id", label: "Actor", options: (members.data?.items ?? []).map((m) => ({ value: m.user_id, label: m.full_name })) },
          ]}
        />
        <div className="flex flex-wrap gap-3">
          <label className="flex flex-col text-xs text-muted">
            From
            <Input type="date" value={get("date_from")} onChange={(e) => set({ date_from: e.target.value })} className="mt-1 w-40" />
          </label>
          <label className="flex flex-col text-xs text-muted">
            To
            <Input type="date" value={get("date_to")} onChange={(e) => set({ date_to: e.target.value })} className="mt-1 w-40" />
          </label>
        </div>
        <Card className="overflow-hidden">
          <QueryBoundary query={query} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title="No audit events match" />}>
            {(d) => (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-border bg-surface-muted text-xs uppercase tracking-wide text-muted">
                        <th scope="col" className="w-8 px-3 py-2.5" />
                        <th scope="col" className="px-3 py-2.5">When</th>
                        <th scope="col" className="px-3 py-2.5">Action</th>
                        <th scope="col" className="px-3 py-2.5">Entity</th>
                        <th scope="col" className="px-3 py-2.5">Actor</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.items.map((e) => (
                        <Fragment key={e.id}>
                          <tr className="border-b border-border hover:bg-surface-muted">
                            <td className="px-3 py-2">
                              <button
                                type="button"
                                aria-expanded={open === e.id}
                                aria-label={`${open === e.id ? "Hide" : "Show"} details of ${e.action}`}
                                onClick={() => setOpen(open === e.id ? null : e.id)}
                              >
                                {open === e.id ? <ChevronDown className="size-4" aria-hidden /> : <ChevronRight className="size-4" aria-hidden />}
                              </button>
                            </td>
                            <td className="whitespace-nowrap px-3 py-2"><DateTime value={e.created_at} /></td>
                            <td className="px-3 py-2 font-mono text-xs">{e.action}</td>
                            <td className="px-3 py-2">{e.entity_type}</td>
                            <td className="px-3 py-2">{e.actor_id ? (actors.get(e.actor_id) ?? e.actor_id.slice(0, 8)) : "System"}</td>
                          </tr>
                          {open === e.id && (
                            <tr className="border-b border-border bg-surface-muted/50">
                              <td colSpan={5} className="px-4 py-3">
                                <div className="grid gap-3 md:grid-cols-2">
                                  <Json label="Before" value={e.before} />
                                  <Json label="After" value={e.after} />
                                </div>
                                <p className="mt-2 break-all text-xs text-muted">
                                  Entity: {e.entity_id ?? "—"}
                                  {e.request_id && <> · Request ID: {e.request_id}</>}
                                </p>
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      ))}
                    </tbody>
                  </table>
                </div>
                <nav aria-label="Pagination" className="flex items-center justify-between border-t border-border px-4 py-3">
                  <p className="num text-xs text-muted">{d.total} events</p>
                  <div className="flex items-center gap-2">
                    <Button size="sm" disabled={page <= 1} onClick={() => set({ page: page - 1 })}>
                      Previous
                    </Button>
                    <span className="num text-xs text-muted">
                      {page} / {lastPage}
                    </span>
                    <Button size="sm" disabled={page >= lastPage} onClick={() => set({ page: page + 1 })}>
                      Next
                    </Button>
                  </div>
                </nav>
              </>
            )}
          </QueryBoundary>
        </Card>
      </div>
    </>
  );
}
