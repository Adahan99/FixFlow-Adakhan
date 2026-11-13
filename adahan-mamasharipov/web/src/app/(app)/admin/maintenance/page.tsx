"use client";

import { Play, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Pill } from "@/components/app/badges";
import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { DateTime } from "@/components/app/format-components";
import { FormField } from "@/components/app/form-field";
import { PageHeader } from "@/components/app/page-header";
import { CardSkeleton, EmptyState, QueryBoundary } from "@/components/app/states";
import { useOrgQuery, useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter } from "@/components/ui/dialog";
import { Input, Select, Textarea } from "@/components/ui/input";
import { api, fieldErrors } from "@/lib/api";
import { zonedDate } from "@/lib/format";
import { useSave } from "@/lib/mutations";
import { useAssets, useCategories, useProperties } from "@/lib/queries";
import type { Page, PlanOut, Priority } from "@/lib/types";
import { toast } from "sonner";

function PlanDialog({ onClose }: { onClose: () => void }) {
  const { timezone } = useSession();
  const properties = useProperties();
  const categories = useCategories();
  const [propertyId, setPropertyId] = useState("");
  const assets = useAssets(propertyId || undefined);
  const [assetId, setAssetId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<Priority>("NORMAL");
  const [recurrence, setRecurrence] = useState<"WEEKLY" | "MONTHLY">("MONTHLY");
  const [first, setFirst] = useState(zonedDate(new Date(), timezone));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const valid = assetId && categoryId && title.trim().length >= 5 && first;
  const create = useSave({
    fn: () => api("/maintenance-plans", { body: { asset_id: assetId, category_id: categoryId, title: title.trim(), description: description.trim(), priority, first_date: first, recurrence } }),
    success: "Plan created",
    onDone: onClose,
    onFail: (e) => {
      const mapped = fieldErrors(e);
      if (Object.keys(mapped).length) {
        setErrors(mapped);
        return true;
      }
    },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && !create.isPending && onClose()}>
      <DialogContent title="New maintenance plan" description="Requests are generated automatically for every due date.">
        <form
          className="grid gap-4 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid && !create.isPending) create.mutate(undefined);
          }}
        >
          <FormField label="Property" required>
            <Select value={propertyId} onChange={(e) => (setPropertyId(e.target.value), setAssetId(""))}>
              <option value="">Select…</option>
              {properties.data?.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Equipment" required hint="Active equipment only." error={errors.asset_id}>
            <Select value={assetId} onChange={(e) => setAssetId(e.target.value)} disabled={!propertyId}>
              <option value="">Select…</option>
              {assets.data?.items
                .filter((a) => a.status === "ACTIVE")
                .map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.code} · {a.name}
                  </option>
                ))}
            </Select>
          </FormField>
          <div className="sm:col-span-2">
            <FormField label="Title" required error={errors.title}>
              <Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} />
            </FormField>
          </div>
          <FormField label="Category" required error={errors.category_id}>
            <Select value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
              <option value="">Select…</option>
              {categories.data?.items.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Priority">
            <Select value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
              <option value="LOW">Low</option>
              <option value="NORMAL">Normal</option>
              <option value="HIGH">High</option>
            </Select>
          </FormField>
          <FormField label="Repeats">
            <Select value={recurrence} onChange={(e) => setRecurrence(e.target.value as "WEEKLY" | "MONTHLY")}>
              <option value="WEEKLY">Weekly</option>
              <option value="MONTHLY">Monthly</option>
            </Select>
          </FormField>
          <FormField label="First date" hint={recurrence === "MONTHLY" ? "On the 29th–31st, shorter months use their last day." : undefined}>
            <Input type="date" value={first} onChange={(e) => setFirst(e.target.value)} />
          </FormField>
          <div className="sm:col-span-2">
            <FormField label="Instructions (optional)">
              <Textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={3000} />
            </FormField>
            <DialogFooter>
              <Button onClick={onClose} disabled={create.isPending}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" loading={create.isPending} disabled={!valid}>
                Create plan
              </Button>
            </DialogFooter>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function HistoryDialog({ planId, onClose }: { planId: string; onClose: () => void }) {
  const query = useOrgQuery(["plan", planId], () => api<PlanOut>(`/maintenance-plans/${planId}`));
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title="Generated requests" side="right" className="max-w-md">
        <QueryBoundary query={query} skeleton={<CardSkeleton lines={5} />}>
          {(p) => (
            <div className="space-y-3">
              <p className="text-sm text-muted">
                Next occurrence: {p.next_occurrence ? <DateTime value={`${p.next_occurrence}T00:00:00Z`} dateOnly /> : "none (plan or equipment inactive)"}
              </p>
              {p.history?.length ? (
                <ul className="divide-y divide-border">
                  {p.history.map((h) => (
                    <li key={h.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                      <Link href={`/dispatcher/requests/${h.id}`} className="text-accent hover:underline">
                        <DateTime value={`${h.occurrence_date}T00:00:00Z`} dateOnly />
                      </Link>
                      <span className="text-xs text-muted">{h.status.toLowerCase().replace("_", " ")}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState title="Nothing generated yet" />
              )}
            </div>
          )}
        </QueryBoundary>
      </DialogContent>
    </Dialog>
  );
}

export default function MaintenancePage() {
  const { timezone } = useSession();
  const [creating, setCreating] = useState(false);
  const [history, setHistory] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<PlanOut | null>(null);
  const [asOf, setAsOf] = useState(zonedDate(new Date(), timezone));
  const query = useOrgQuery(["plans"], () => api<Page<PlanOut>>("/maintenance-plans", { query: { page_size: 100 } }));
  const toggle = useSave({
    fn: (p: PlanOut) => api(`/maintenance-plans/${p.id}`, { method: "PATCH", body: { is_active: !p.is_active } }),
    success: (_r, p) => (p.is_active ? "Plan disabled" : "Plan enabled"),
  });
  const remove = useSave({ fn: (id: string) => api(`/maintenance-plans/${id}`, { method: "DELETE" }), success: "Plan deleted" });
  const generate = useSave({
    fn: () => api<{ created: number }>("/maintenance-plans/generate", { method: "POST", query: { as_of: asOf } }),
    success: (r) => (r.created === 0 ? "Nothing new to generate" : `${r.created} request(s) generated`),
  });

  return (
    <>
      <PageHeader
        title="Maintenance plans"
        description="Recurring preventive maintenance that creates requests by itself."
        actions={
          <Button variant="primary" onClick={() => setCreating(true)}>
            <Plus className="size-4" aria-hidden /> New plan
          </Button>
        }
      />
      <div className="space-y-6">
        <Card className="flex flex-wrap items-end gap-3 p-4">
          <FormField label="Generate due requests up to" hint="Safe to repeat: existing dates are never duplicated.">
            <Input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} className="w-44" />
          </FormField>
          <Button loading={generate.isPending} disabled={!asOf} onClick={() => generate.mutate(undefined)}>
            <Play className="size-4" aria-hidden /> Generate now
          </Button>
        </Card>
        <Card>
          <QueryBoundary query={query} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title="No plans yet" description="Create a plan for a machine that needs regular service." />}>
            {(d) => (
              <ul className="divide-y divide-border">
                {d.items.map((p) => (
                  <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{p.title}</p>
                      <p className="text-xs text-muted">
                        {p.recurrence === "WEEKLY" ? "Weekly" : "Monthly"} · {p.priority.toLowerCase()} priority · next:{" "}
                        {p.next_occurrence ? <DateTime value={`${p.next_occurrence}T00:00:00Z`} dateOnly /> : "—"}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Pill tone={p.is_active ? "success" : "neutral"}>{p.is_active ? "Active" : "Disabled"}</Pill>
                      <Button size="sm" onClick={() => setHistory(p.id)}>
                        History
                      </Button>
                      <Button size="sm" onClick={() => toggle.mutate(p)} loading={toggle.isPending && toggle.variables?.id === p.id}>
                        {p.is_active ? "Disable" : "Enable"}
                      </Button>
                      <Button size="sm" variant="ghost" className="text-danger" onClick={() => setDeleting(p)}>
                        Delete
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </QueryBoundary>
        </Card>
      </div>
      {creating && <PlanDialog onClose={() => setCreating(false)} />}
      {history && <HistoryDialog planId={history} onClose={() => setHistory(null)} />}
      {deleting && (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setDeleting(null)}
          title={`Delete “${deleting.title}”?`}
          description="Only plans that never generated requests can be deleted; otherwise disable the plan."
          confirmLabel="Delete"
          destructive
          onConfirm={() => remove.mutateAsync(deleting.id).catch((e) => (toast.error(e instanceof Error ? e.message : "Cannot delete"), Promise.reject(e)))}
        />
      )}
    </>
  );
}
