"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { Pill, type Tone } from "@/components/app/badges";
import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { Money } from "@/components/app/format-components";
import { FormField } from "@/components/app/form-field";
import { useOrgQuery, useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/input";
import { api, describeError } from "@/lib/api";
import { formatDuration, parseMoneyToTyiyn, tyiyinToInput } from "@/lib/format";
import type { EstimateOut, InventoryItemOut, Page, RequestDetail } from "@/lib/types";

const STATUS: Record<EstimateOut["status"], { label: string; tone: Tone }> = {
  DRAFT: { label: "Draft", tone: "neutral" },
  AWAITING_APPROVAL: { label: "Awaiting approval", tone: "warning" },
  APPROVED: { label: "Approved", tone: "success" },
  REJECTED: { label: "Rejected", tone: "danger" },
  SUPERSEDED: { label: "Superseded", tone: "neutral" },
};

function useEstimates(requestId: string) {
  return useOrgQuery(["request", requestId, "estimates"], () => api<EstimateOut[]>(`/requests/${requestId}/estimates`));
}

function EstimateSummary({ estimate }: { estimate: EstimateOut }) {
  return (
    <div className="space-y-2 text-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="num font-medium">Version {estimate.version}</span>
        <Pill tone={STATUS[estimate.status].tone}>{STATUS[estimate.status].label}</Pill>
      </div>
      <dl className="num space-y-1">
        <div className="flex justify-between gap-2">
          <dt className="text-muted">Labor ({formatDuration(estimate.labor_minutes)})</dt>
          <dd>
            <Money tyiyn={estimate.labor_total_tyiyn} currency={estimate.currency} />
          </dd>
        </div>
        {estimate.lines.map((l) => (
          <div key={l.id} className="flex justify-between gap-2">
            <dt className="min-w-0 truncate text-muted">
              {l.description} × {l.quantity}
            </dt>
            <dd>
              <Money tyiyn={l.total_tyiyn} currency={estimate.currency} />
            </dd>
          </div>
        ))}
        <div className="flex justify-between gap-2 border-t border-border pt-1 font-semibold">
          <dt>Total</dt>
          <dd>
            <Money tyiyn={estimate.total_tyiyn} currency={estimate.currency} />
          </dd>
        </div>
      </dl>
      {estimate.decision_reason && <p className="text-xs text-muted">Reason: {estimate.decision_reason}</p>}
    </div>
  );
}

/** Right-column estimate card: customers decide, staff manage versions (EST-01..04). */
export function EstimateCard({ request }: { request: RequestDetail }) {
  const { orgId, role } = useSession();
  const client = useQueryClient();
  const estimates = useEstimates(request.id);
  const [editorOpen, setEditorOpen] = useState(false);
  const [rejecting, setRejecting] = useState<EstimateOut | null>(null);
  const staff = role !== "CUSTOMER";
  const list = estimates.data ?? [];
  const current = list.find((e) => e.status !== "SUPERSEDED") ?? null;
  const refresh = () => client.invalidateQueries({ queryKey: [orgId] });

  const decide = useMutation({
    mutationFn: ({ id, decision, reason }: { id: string; decision: "APPROVE" | "REJECT"; reason?: string }) =>
      api(`/estimates/${id}/decision`, { body: { decision, reason: reason || null } }),
    onSuccess: (_d, v) => {
      toast.success(v.decision === "APPROVE" ? "Estimate approved" : "Estimate rejected");
      void refresh();
    },
    onError: (e) => toast.error(describeError(e)),
  });

  return (
    <Card>
      <CardHeader
        title="Estimate"
        action={
          staff && request.status !== "SUBMITTED" ? (
            <Button size="sm" onClick={() => setEditorOpen(true)}>
              {current ? "Manage" : "Create"}
            </Button>
          ) : undefined
        }
      />
      <CardBody className="space-y-3">
        {estimates.isPending && <p className="text-sm text-muted">Loading…</p>}
        {estimates.isError && <p className="text-sm text-danger">Could not load the estimate.</p>}
        {estimates.data && !current && <p className="text-sm text-muted">No estimate yet.</p>}
        {current && <EstimateSummary estimate={current} />}
        {!staff && current?.status === "AWAITING_APPROVAL" && (
          <div className="flex gap-2">
            <Button
              variant="primary"
              className="flex-1"
              loading={decide.isPending && decide.variables?.decision === "APPROVE"}
              onClick={() => decide.mutate({ id: current.id, decision: "APPROVE" })}
            >
              Approve
            </Button>
            <Button className="flex-1" onClick={() => setRejecting(current)}>
              Reject
            </Button>
          </div>
        )}
      </CardBody>
      {rejecting && (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setRejecting(null)}
          title="Reject estimate"
          description="Tell the team what to change; they can send a new version."
          confirmLabel="Reject estimate"
          destructive
          reason={{ label: "Reason", minLength: 3 }}
          onConfirm={(reason) => decide.mutateAsync({ id: rejecting.id, decision: "REJECT", reason })}
        />
      )}
      {editorOpen && <EstimateEditor request={request} estimates={list} onClose={() => setEditorOpen(false)} />}
    </Card>
  );
}

interface LineDraft {
  key: string;
  description: string;
  quantity: string;
  price: string;
  inventory_item_id: string;
}

function EstimateEditor({
  request,
  estimates,
  onClose,
}: {
  request: RequestDetail;
  estimates: EstimateOut[];
  onClose: () => void;
}) {
  const { orgId } = useSession();
  const client = useQueryClient();
  const draft = estimates.find((e) => e.status === "DRAFT") ?? null;
  const awaiting = estimates.find((e) => e.status === "AWAITING_APPROVAL") ?? null;
  const base = draft ?? estimates.find((e) => e.status !== "SUPERSEDED") ?? null;
  const inventory = useOrgQuery(["inventory", "options"], () => api<Page<InventoryItemOut>>("/inventory", { query: { page_size: 100 } }));

  const [labor, setLabor] = useState(String(base?.labor_minutes ?? 60));
  const [rate, setRate] = useState(tyiyinToInput(base?.labor_rate_per_hour_tyiyn ?? 0));
  const [lines, setLines] = useState<LineDraft[]>(
    (base?.lines ?? []).map((l) => ({
      key: l.id,
      description: l.description,
      quantity: String(l.quantity),
      price: tyiyinToInput(l.unit_price_tyiyn),
      inventory_item_id: l.inventory_item_id ?? "",
    })),
  );
  const [withdrawing, setWithdrawing] = useState(false);

  const parsed = useMemo(() => {
    const laborMinutes = Number(labor);
    const rateTyiyn = parseMoneyToTyiyn(rate);
    const lineValues = lines.map((l) => ({
      description: l.description.trim(),
      quantity: Number(l.quantity),
      unit_price_tyiyn: parseMoneyToTyiyn(l.price),
      inventory_item_id: l.inventory_item_id || null,
    }));
    const valid =
      Number.isInteger(laborMinutes) &&
      laborMinutes >= 0 &&
      rateTyiyn !== null &&
      lineValues.every((l) => l.description && Number.isInteger(l.quantity) && l.quantity > 0 && l.unit_price_tyiyn !== null);
    const laborTotal = rateTyiyn !== null && Number.isInteger(laborMinutes) ? Math.round((laborMinutes * rateTyiyn) / 60) : 0;
    const materials = lineValues.reduce((s, l) => s + (l.unit_price_tyiyn ?? 0) * (Number.isInteger(l.quantity) ? l.quantity : 0), 0);
    return { valid, laborMinutes, rateTyiyn, lineValues, preview: laborTotal + materials };
  }, [labor, rate, lines]);

  const body = () => ({
    labor_minutes: parsed.laborMinutes,
    labor_rate_per_hour_tyiyn: parsed.rateTyiyn,
    lines: parsed.lineValues,
  });
  const done = (message: string) => {
    toast.success(message);
    void client.invalidateQueries({ queryKey: [orgId] });
  };

  const save = useMutation({
    mutationFn: () =>
      draft
        ? api<EstimateOut>(`/estimates/${draft.id}`, { method: "PUT", body: body() })
        : api<EstimateOut>(`/requests/${request.id}/estimates`, { body: body() }),
    onSuccess: () => done("Draft saved"),
    onError: (e) => toast.error(describeError(e)),
  });
  const submit = useMutation({
    mutationFn: async () => {
      const saved = draft
        ? await api<EstimateOut>(`/estimates/${draft.id}`, { method: "PUT", body: body() })
        : await api<EstimateOut>(`/requests/${request.id}/estimates`, { body: body() });
      return api(`/estimates/${saved.id}/submit`, { method: "POST" });
    },
    onSuccess: () => {
      done("Estimate sent to the customer for approval");
      onClose();
    },
    onError: (e) => toast.error(describeError(e)),
  });
  const withdraw = useMutation({
    mutationFn: (reason: string) => api(`/estimates/${awaiting!.id}/withdraw`, { body: { reason } }),
    onSuccess: () => done("Estimate withdrawn"),
  });

  const editable = !awaiting;
  const setLine = (key: string, patch: Partial<LineDraft>) =>
    setLines((all) => all.map((l) => (l.key === key ? { ...l, ...patch } : l)));

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent side="right" className="max-w-xl" title="Estimate" description="Amounts are in KGS. Totals are recalculated by the server.">
        <div className="space-y-5">
          {estimates.length > 0 && (
            <section aria-label="Versions">
              <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Versions</h3>
              <ul className="space-y-1.5">
                {estimates.map((e) => (
                  <li key={e.id} className="flex items-center justify-between gap-2 text-sm">
                    <span className="num">v{e.version}</span>
                    <Pill tone={STATUS[e.status].tone}>{STATUS[e.status].label}</Pill>
                    <Money tyiyn={e.total_tyiyn} currency={e.currency} />
                  </li>
                ))}
              </ul>
            </section>
          )}

          {awaiting ? (
            <div className="space-y-3">
              <EstimateSummary estimate={awaiting} />
              <p className="text-sm text-muted">Waiting for the customer. Withdraw it to prepare a new version.</p>
              <Button onClick={() => setWithdrawing(true)}>Withdraw estimate</Button>
            </div>
          ) : (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                if (parsed.valid && !submit.isPending) submit.mutate();
              }}
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField label="Labor minutes" required>
                  <Input inputMode="numeric" value={labor} onChange={(e) => setLabor(e.target.value)} disabled={!editable} />
                </FormField>
                <FormField label="Labor rate per hour (KGS)" required>
                  <Input inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} disabled={!editable} />
                </FormField>
              </div>
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-medium">Materials and extras</h3>
                  <Button
                    size="sm"
                    onClick={() => setLines((l) => [...l, { key: crypto.randomUUID(), description: "", quantity: "1", price: "0.00", inventory_item_id: "" }])}
                  >
                    <Plus className="size-4" aria-hidden /> Add line
                  </Button>
                </div>
                {lines.map((l) => (
                  <div key={l.key} className="grid grid-cols-[1fr_72px_96px_36px] items-end gap-2 max-sm:grid-cols-2">
                    <div className="max-sm:col-span-2 space-y-1.5">
                      <Select
                        aria-label="Inventory item"
                        value={l.inventory_item_id}
                        onChange={(e) => {
                          const item = inventory.data?.items.find((i) => i.id === e.target.value);
                          setLine(l.key, {
                            inventory_item_id: e.target.value,
                            ...(item ? { description: item.name, price: tyiyinToInput(item.unit_price_tyiyn) } : {}),
                          });
                        }}
                      >
                        <option value="">Custom line</option>
                        {inventory.data?.items.map((i) => (
                          <option key={i.id} value={i.id}>
                            {i.name} ({i.quantity} in stock)
                          </option>
                        ))}
                      </Select>
                      <Input aria-label="Description" placeholder="Description" value={l.description} onChange={(e) => setLine(l.key, { description: e.target.value })} />
                    </div>
                    <Input aria-label="Quantity" inputMode="numeric" value={l.quantity} onChange={(e) => setLine(l.key, { quantity: e.target.value })} />
                    <Input aria-label="Unit price (KGS)" inputMode="decimal" value={l.price} onChange={(e) => setLine(l.key, { price: e.target.value })} />
                    <Button variant="ghost" size="icon" aria-label="Remove line" onClick={() => setLines((all) => all.filter((x) => x.key !== l.key))}>
                      <Trash2 className="size-4" aria-hidden />
                    </Button>
                  </div>
                ))}
              </div>
              <p className="num flex justify-between border-t border-border pt-3 text-sm font-semibold">
                <span>Estimated total</span>
                <Money tyiyn={parsed.preview} />
              </p>
              <div className="flex justify-end gap-2">
                <Button onClick={() => save.mutate()} loading={save.isPending} disabled={!parsed.valid || submit.isPending}>
                  Save draft
                </Button>
                <Button type="submit" variant="primary" loading={submit.isPending} disabled={!parsed.valid || save.isPending}>
                  Send for approval
                </Button>
              </div>
            </form>
          )}
        </div>
        {withdrawing && (
          <ConfirmDialog
            open
            onOpenChange={(o) => !o && setWithdrawing(false)}
            title="Withdraw estimate"
            confirmLabel="Withdraw"
            reason={{ label: "Reason", minLength: 3 }}
            onConfirm={(r) => withdraw.mutateAsync(r)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
