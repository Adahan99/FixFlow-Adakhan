"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Building2, Plus, Wrench } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import * as z from "zod";
import { Pill, type Tone } from "@/components/app/badges";
import { DateTime, Truncate } from "@/components/app/format-components";
import { FormField } from "@/components/app/form-field";
import { PageHeader } from "@/components/app/page-header";
import { CardSkeleton, EmptyState, QueryBoundary } from "@/components/app/states";
import { useOrgQuery, useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter } from "@/components/ui/dialog";
import { Input, Select, Textarea } from "@/components/ui/input";
import { useUrlParams } from "@/hooks/use-url-params";
import { api, describeError, fieldErrors } from "@/lib/api";
import { useAssets, useProperties } from "@/lib/queries";
import type { AssetDetail, AssetOut, MemberOut, Page, PropertyOut } from "@/lib/types";
import { cn } from "@/lib/utils";

const ASSET_TONE: Record<AssetOut["status"], { label: string; tone: Tone }> = {
  ACTIVE: { label: "Active", tone: "success" },
  OUT_OF_SERVICE: { label: "Out of service", tone: "warning" },
  RETIRED: { label: "Retired", tone: "neutral" },
};

const propertySchema = z.object({
  name: z.string().trim().min(2, "Enter a name").max(255),
  address: z.string().trim().min(3, "Enter an address").max(500),
  contact_instructions: z.string().max(2000),
});

function PropertyDialog({ property, onClose }: { property: PropertyOut | null; onClose: () => void }) {
  const { orgId } = useSession();
  const client = useQueryClient();
  const members = useOrgQuery(["members", "CUSTOMER"], () => api<Page<MemberOut>>("/members", { query: { role: "CUSTOMER", page_size: 100 } }));
  const [customers, setCustomers] = useState<string[]>([]);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<z.infer<typeof propertySchema>>({
    resolver: zodResolver(propertySchema),
    defaultValues: { name: property?.name ?? "", address: property?.address ?? "", contact_instructions: property?.contact_instructions ?? "" },
  });
  const save = useMutation({
    mutationFn: (v: z.infer<typeof propertySchema>) =>
      property
        ? api(`/properties/${property.id}`, { method: "PATCH", body: v })
        : api("/properties", { body: { ...v, customer_ids: customers } }),
    onSuccess: () => {
      toast.success(property ? "Property updated" : "Property created");
      void client.invalidateQueries({ queryKey: [orgId, "properties"] });
      onClose();
    },
    onError: (e) => {
      const mapped = fieldErrors(e);
      const names = Object.keys(mapped).filter((k) => k in propertySchema.shape);
      names.forEach((k) => setError(k as keyof z.infer<typeof propertySchema>, { message: mapped[k] }));
      if (names.length === 0) toast.error(describeError(e));
    },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && !save.isPending && onClose()}>
      <DialogContent title={property ? "Edit property" : "New property"}>
        <form className="space-y-4" onSubmit={handleSubmit((v) => save.mutate(v))} noValidate>
          <FormField label="Name" required error={errors.name?.message}>
            <Input {...register("name")} />
          </FormField>
          <FormField label="Address" required error={errors.address?.message}>
            <Input {...register("address")} />
          </FormField>
          <FormField label="Access instructions" hint="Visible to staff and technicians only." error={errors.contact_instructions?.message}>
            <Textarea rows={2} {...register("contact_instructions")} />
          </FormField>
          {!property && (
            <fieldset className="space-y-1.5">
              <legend className="text-sm font-medium">Customers with access</legend>
              {members.data?.items.length === 0 && <p className="text-xs text-muted">No customers yet.</p>}
              {members.data?.items.map((m) => (
                <label key={m.user_id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={customers.includes(m.user_id)}
                    onChange={(e) => setCustomers((c) => (e.target.checked ? [...c, m.user_id] : c.filter((x) => x !== m.user_id)))}
                  />
                  {m.full_name} <span className="text-xs text-muted">{m.email}</span>
                </label>
              ))}
            </fieldset>
          )}
          <DialogFooter>
            <Button onClick={onClose} disabled={save.isPending}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={save.isPending}>
              Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

const assetSchema = z.object({
  code: z.string().trim().min(1, "Enter a code").max(100),
  name: z.string().trim().min(2, "Enter a name").max(255),
  asset_type: z.string().trim().min(2, "Enter a type").max(100),
});

function AssetCreateDialog({ propertyId, onClose }: { propertyId: string; onClose: () => void }) {
  const { orgId } = useSession();
  const client = useQueryClient();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<z.infer<typeof assetSchema>>({ resolver: zodResolver(assetSchema), defaultValues: { code: "", name: "", asset_type: "" } });
  const save = useMutation({
    mutationFn: (v: z.infer<typeof assetSchema>) => api("/assets", { body: { ...v, property_id: propertyId } }),
    onSuccess: () => {
      toast.success("Equipment added");
      void client.invalidateQueries({ queryKey: [orgId, "assets"] });
      onClose();
    },
    onError: (e) => {
      const mapped = fieldErrors(e);
      if (mapped.code) setError("code", { message: mapped.code });
      else toast.error(describeError(e));
    },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && !save.isPending && onClose()}>
      <DialogContent title="Add equipment">
        <form className="space-y-4" onSubmit={handleSubmit((v) => save.mutate(v))} noValidate>
          <FormField label="Code" required error={errors.code?.message} hint="Unique inside the organization, e.g. CH-01.">
            <Input {...register("code")} />
          </FormField>
          <FormField label="Name" required error={errors.name?.message}>
            <Input {...register("name")} />
          </FormField>
          <FormField label="Type" required error={errors.asset_type?.message}>
            <Input {...register("asset_type")} placeholder="HVAC, Plumbing, Electrical…" />
          </FormField>
          <DialogFooter>
            <Button onClick={onClose} disabled={save.isPending}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={save.isPending}>
              Add
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** ASSET-04/05: equipment detail with open requests and the full service history. */
function AssetDialog({ assetId, onClose }: { assetId: string; onClose: () => void }) {
  const { orgId } = useSession();
  const client = useQueryClient();
  const query = useOrgQuery(["asset", assetId], () => api<AssetDetail>(`/assets/${assetId}`));
  const setStatus = useMutation({
    mutationFn: (status: AssetOut["status"]) => api(`/assets/${assetId}`, { method: "PATCH", body: { status } }),
    onSuccess: () => {
      toast.success("Equipment status updated");
      void client.invalidateQueries({ queryKey: [orgId] });
    },
    onError: (e) => toast.error(describeError(e)),
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent side="right" className="max-w-lg" title="Equipment">
        <QueryBoundary query={query} skeleton={<CardSkeleton lines={6} />}>
          {(a) => (
            <div className="space-y-5">
              <div>
                <p className="text-base font-semibold">
                  {a.code} · {a.name}
                </p>
                <p className="text-sm text-muted">{a.asset_type}</p>
              </div>
              <FormField label="Status">
                <Select value={a.status} onChange={(e) => setStatus.mutate(e.target.value as AssetOut["status"])} disabled={a.status === "RETIRED" || setStatus.isPending}>
                  <option value="ACTIVE">Active</option>
                  <option value="OUT_OF_SERVICE">Out of service</option>
                  <option value="RETIRED">Retired (final)</option>
                </Select>
              </FormField>
              <section>
                <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Open requests</h3>
                {a.open_requests.length === 0 ? (
                  <p className="text-sm text-muted">None.</p>
                ) : (
                  <ul className="space-y-1">
                    {a.open_requests.map((r) => (
                      <li key={r.id}>
                        <Link href={`/dispatcher/requests/${r.id}`} className="text-sm text-accent hover:underline">
                          {r.title}
                        </Link>{" "}
                        <span className="text-xs text-muted">{r.status.toLowerCase().replace("_", " ")}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              <section>
                <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">
                  Service history{a.last_completed_at && <> · last completed <DateTime value={a.last_completed_at} dateOnly /></>}
                </h3>
                {a.history.length === 0 ? (
                  <p className="text-sm text-muted">No service recorded yet.</p>
                ) : (
                  <ol className="space-y-3">
                    {a.history.map((h, i) => (
                      <li key={i} className="text-sm">
                        <p className="break-words">{h.summary}</p>
                        <p className="text-xs text-muted">
                          <DateTime value={h.occurred_at} />
                          {h.service_request_id && (
                            <>
                              {" · "}
                              <Link href={`/dispatcher/requests/${h.service_request_id}`} className="text-accent hover:underline">
                                request
                              </Link>
                            </>
                          )}
                        </p>
                      </li>
                    ))}
                  </ol>
                )}
              </section>
            </div>
          )}
        </QueryBoundary>
      </DialogContent>
    </Dialog>
  );
}

export default function PropertiesPage() {
  const { get, set } = useUrlParams();
  const properties = useProperties();
  const selected = get("property") || properties.data?.items[0]?.id;
  const assets = useAssets(selected);
  const [editing, setEditing] = useState<PropertyOut | "new" | null>(null);
  const [addAsset, setAddAsset] = useState(false);
  const [assetId, setAssetId] = useState<string | null>(null);
  const current = properties.data?.items.find((p) => p.id === selected);

  return (
    <>
      <PageHeader
        title="Properties & equipment"
        description="Sites, their equipment and the service history of each machine."
        actions={
          <Button variant="primary" onClick={() => setEditing("new")}>
            <Plus className="size-4" aria-hidden /> New property
          </Button>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
        <Card className="self-start overflow-hidden">
          <CardHeader title="Properties" />
          <QueryBoundary
            query={properties}
            isEmpty={(d) => d.items.length === 0}
            empty={<EmptyState icon={Building2} title="No properties yet" action={<Button variant="primary" onClick={() => setEditing("new")}>Create one</Button>} />}
          >
            {(d) => (
              <ul className="divide-y divide-border">
                {d.items.map((p) => (
                  <li key={p.id}>
                    <button
                      type="button"
                      onClick={() => set({ property: p.id })}
                      aria-current={p.id === selected}
                      className={cn("block w-full px-4 py-3 text-left hover:bg-surface-muted", p.id === selected && "bg-accent-soft")}
                    >
                      <Truncate text={p.name} className="text-sm font-medium" />
                      <Truncate text={p.address} className="text-xs text-muted" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </QueryBoundary>
        </Card>

        <Card>
          <CardHeader
            title={current ? current.name : "Equipment"}
            action={
              current && (
                <div className="flex gap-2">
                  <Button size="sm" onClick={() => setEditing(current)}>
                    Edit
                  </Button>
                  <Button size="sm" variant="primary" onClick={() => setAddAsset(true)}>
                    <Plus className="size-4" aria-hidden /> Equipment
                  </Button>
                </div>
              )
            }
          />
          {!selected ? (
            <EmptyState title="Select a property" />
          ) : (
            <QueryBoundary
              query={assets}
              isEmpty={(d) => d.items.length === 0}
              empty={<EmptyState icon={Wrench} title="No equipment registered" description="Add machines to track their service history." />}
            >
              {(d) => (
                <ul className="divide-y divide-border">
                  {d.items.map((a) => (
                    <li key={a.id}>
                      <button type="button" onClick={() => setAssetId(a.id)} className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-surface-muted">
                        <span className="min-w-0">
                          <span className="block truncate text-sm font-medium">
                            {a.code} · {a.name}
                          </span>
                          <span className="block truncate text-xs text-muted">{a.asset_type}</span>
                        </span>
                        <Pill tone={ASSET_TONE[a.status].tone}>{ASSET_TONE[a.status].label}</Pill>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </QueryBoundary>
          )}
          {current && current.contact_instructions && (
            <CardBody className="border-t border-border text-sm text-muted">Access: {current.contact_instructions}</CardBody>
          )}
        </Card>
      </div>
      {editing && <PropertyDialog property={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {addAsset && selected && <AssetCreateDialog propertyId={selected} onClose={() => setAddAsset(false)} />}
      {assetId && <AssetDialog assetId={assetId} onClose={() => setAssetId(null)} />}
    </>
  );
}
