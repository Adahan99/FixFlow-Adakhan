"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { Pill } from "@/components/app/badges";
import { DataTable, type Column } from "@/components/app/data-table";
import { DateTime, Money, Truncate } from "@/components/app/format-components";
import { FilterBar } from "@/components/app/filter-bar";
import { FormField } from "@/components/app/form-field";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, QueryBoundary } from "@/components/app/states";
import { useOrgQuery } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useUrlParams } from "@/hooks/use-url-params";
import { api, fieldErrors } from "@/lib/api";
import { parseMoneyToTyiyn, tyiyinToInput } from "@/lib/format";
import { useSave } from "@/lib/mutations";
import type { InventoryItemOut, Page } from "@/lib/types";

interface Adjustment {
  id: string;
  delta: number;
  quantity_after: number;
  reason: string;
  created_at: string;
}

function ItemDialog({ item, onClose }: { item: InventoryItemOut | null; onClose: () => void }) {
  const [code, setCode] = useState(item?.code ?? "");
  const [name, setName] = useState(item?.name ?? "");
  const [unit, setUnit] = useState(item?.unit ?? "pcs");
  const [quantity, setQuantity] = useState("0");
  const [threshold, setThreshold] = useState(String(item?.reorder_threshold ?? 0));
  const [price, setPrice] = useState(tyiyinToInput(item?.unit_price_tyiyn ?? 0));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const priceTyiyn = parseMoneyToTyiyn(price);
  const valid = name.trim().length > 0 && (item !== null || code.trim().length > 0) && priceTyiyn !== null && Number.isInteger(Number(threshold)) && Number(threshold) >= 0;
  const save = useSave({
    fn: () =>
      item
        ? api(`/inventory/${item.id}`, { method: "PATCH", body: { name: name.trim(), unit: unit.trim(), reorder_threshold: Number(threshold), unit_price_tyiyn: priceTyiyn } })
        : api("/inventory", { body: { code: code.trim(), name: name.trim(), unit: unit.trim() || "pcs", quantity: Number(quantity) || 0, reorder_threshold: Number(threshold), unit_price_tyiyn: priceTyiyn } }),
    success: item ? "Item updated" : "Item created",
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
    <Dialog open onOpenChange={(o) => !o && !save.isPending && onClose()}>
      <DialogContent title={item ? "Edit item" : "New item"}>
        <form
          className="grid gap-4 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid && !save.isPending) save.mutate(undefined);
          }}
        >
          <FormField label="Code" required={!item} error={errors.code} hint={item ? "Codes cannot be changed." : undefined}>
            <Input value={code} onChange={(e) => setCode(e.target.value)} disabled={item !== null} />
          </FormField>
          <FormField label="Name" required error={errors.name}>
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </FormField>
          <FormField label="Unit">
            <Input value={unit} onChange={(e) => setUnit(e.target.value)} />
          </FormField>
          <FormField label="Unit price (KGS)" required error={price && priceTyiyn === null ? "Use a number with up to 2 decimals" : errors.unit_price_tyiyn}>
            <Input inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} />
          </FormField>
          <FormField label="Reorder threshold" error={errors.reorder_threshold}>
            <Input inputMode="numeric" value={threshold} onChange={(e) => setThreshold(e.target.value)} />
          </FormField>
          {!item && (
            <FormField label="Initial quantity">
              <Input inputMode="numeric" value={quantity} onChange={(e) => setQuantity(e.target.value)} />
            </FormField>
          )}
          <div className="sm:col-span-2">
            <DialogFooter>
              <Button onClick={onClose} disabled={save.isPending}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" loading={save.isPending} disabled={!valid}>
                Save
              </Button>
            </DialogFooter>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function RestockDialog({ item, onClose }: { item: InventoryItemOut; onClose: () => void }) {
  const [quantity, setQuantity] = useState("");
  const [reason, setReason] = useState("");
  const valid = Number.isInteger(Number(quantity)) && Number(quantity) > 0 && reason.trim().length >= 3;
  const save = useSave({
    fn: () => api(`/inventory/${item.id}/restock`, { body: { quantity: Number(quantity), reason: reason.trim() } }),
    success: "Stock updated",
    onDone: onClose,
  });
  return (
    <Dialog open onOpenChange={(o) => !o && !save.isPending && onClose()}>
      <DialogContent title={`Restock ${item.name}`} description={`Currently ${item.quantity} ${item.unit} in stock.`}>
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid && !save.isPending) save.mutate(undefined);
          }}
        >
          <FormField label="Quantity to add" required>
            <Input inputMode="numeric" value={quantity} onChange={(e) => setQuantity(e.target.value)} autoFocus />
          </FormField>
          <FormField label="Reason" required hint="Recorded in the adjustment history, e.g. “Delivery from supplier”.">
            <Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={255} />
          </FormField>
          <DialogFooter>
            <Button onClick={onClose} disabled={save.isPending}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={save.isPending} disabled={!valid}>
              Restock
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function HistoryDialog({ item, onClose }: { item: InventoryItemOut; onClose: () => void }) {
  const query = useOrgQuery(["inventory", item.id, "adjustments"], () => api<Page<Adjustment>>(`/inventory/${item.id}/adjustments`, { query: { page_size: 50 } }));
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={`${item.name}: stock history`} side="right" className="max-w-lg">
        <QueryBoundary query={query} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title="No adjustments yet" />}>
          {(d) => (
            <ul className="divide-y divide-border">
              {d.items.map((a) => (
                <li key={a.id} className="py-2 text-sm">
                  <p className="num flex justify-between">
                    <span className={a.delta > 0 ? "text-success" : "text-danger"}>{a.delta > 0 ? `+${a.delta}` : a.delta}</span>
                    <span className="text-muted">→ {a.quantity_after}</span>
                  </p>
                  <p className="break-words">{a.reason}</p>
                  <p className="text-xs text-muted">
                    <DateTime value={a.created_at} />
                  </p>
                </li>
              ))}
            </ul>
          )}
        </QueryBoundary>
      </DialogContent>
    </Dialog>
  );
}

export default function InventoryPage() {
  const { get, set } = useUrlParams();
  const page = Math.max(1, Number(get("page")) || 1);
  const q = get("q");
  const low = get("low_stock");
  const [dialog, setDialog] = useState<{ kind: "edit" | "restock" | "history"; item: InventoryItemOut | null } | null>(null);
  const query = useOrgQuery(["inventory", q, low, page], (signal) =>
    api<Page<InventoryItemOut>>("/inventory", { query: { q, low_stock: low === "true" ? true : undefined, page, page_size: 20 }, signal }),
  );

  const columns: Column<InventoryItemOut>[] = [
    { id: "name", header: "Item", cell: ({ row }) => (
      <div className="min-w-0">
        <Truncate text={row.original.name} className="font-medium" />
        <span className="num block text-xs text-muted">{row.original.code}</span>
      </div>
    ) },
    { id: "qty", header: "In stock", cell: ({ row }) => (
      <span className="num inline-flex items-center gap-2">
        {row.original.quantity} {row.original.unit}
        {row.original.is_low_stock && <Pill tone="warning">Low stock</Pill>}
      </span>
    ) },
    { id: "threshold", header: "Reorder at", cell: ({ row }) => <span className="num">{row.original.reorder_threshold}</span> },
    { id: "price", header: "Unit price", cell: ({ row }) => <Money tyiyn={row.original.unit_price_tyiyn} /> },
    { id: "actions", header: "", cell: ({ row }) => (
      <div className="flex flex-wrap justify-end gap-1.5">
        <Button size="sm" onClick={(e) => (e.stopPropagation(), setDialog({ kind: "restock", item: row.original }))}>Restock</Button>
        <Button size="sm" variant="ghost" onClick={(e) => (e.stopPropagation(), setDialog({ kind: "history", item: row.original }))}>History</Button>
        <Button size="sm" variant="ghost" onClick={(e) => (e.stopPropagation(), setDialog({ kind: "edit", item: row.original }))}>Edit</Button>
      </div>
    ) },
  ];

  return (
    <>
      <PageHeader
        title="Inventory"
        description="Stock used in estimates and consumed by technicians. Restocks are recorded with a reason."
        actions={
          <Button variant="primary" onClick={() => setDialog({ kind: "edit", item: null })}>
            <Plus className="size-4" aria-hidden /> New item
          </Button>
        }
      />
      <div className="space-y-4">
        <FilterBar searchPlaceholder="Search by code or name" filters={[{ key: "low_stock", label: "Stock", options: [{ value: "true", label: "Low stock only" }] }]} />
        <Card className="overflow-hidden">
          <QueryBoundary query={query} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title={q || low ? "No items match" : "No inventory yet"} />}>
            {(d) => (
              <DataTable data={d.items} columns={columns} total={d.total} page={d.page} pageSize={d.page_size} getRowId={(i) => i.id} fetching={query.isFetching} onPageChange={(p) => set({ page: p })} />
            )}
          </QueryBoundary>
        </Card>
      </div>
      {dialog?.kind === "edit" && <ItemDialog item={dialog.item} onClose={() => setDialog(null)} />}
      {dialog?.kind === "restock" && dialog.item && <RestockDialog item={dialog.item} onClose={() => setDialog(null)} />}
      {dialog?.kind === "history" && dialog.item && <HistoryDialog item={dialog.item} onClose={() => setDialog(null)} />}
    </>
  );
}
