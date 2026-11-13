"use client";

import { Plus, Trash2 } from "lucide-react";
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
import { Input, Select } from "@/components/ui/input";
import { api } from "@/lib/api";
import { zonedLocalToUtcIso } from "@/lib/format";
import { useSave } from "@/lib/mutations";
import { useSkills, useTechnicians } from "@/lib/queries";
import type { MemberOut, Page, TechnicianOut, TimeOffOut } from "@/lib/types";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
interface Window {
  weekday: number;
  start_time: string;
  end_time: string;
}
const hhmm = (t: string) => t.slice(0, 5);

function SkillsTab({ tech }: { tech: TechnicianOut }) {
  const skills = useSkills();
  const [selected, setSelected] = useState(tech.skills.map((s) => s.id));
  const save = useSave({ fn: () => api(`/technicians/${tech.id}/skills`, { method: "PUT", body: { skill_ids: selected } }), success: "Skills saved" });
  return (
    <div className="space-y-3">
      {skills.data?.items.length === 0 && <p className="text-sm text-muted">No skills defined yet (Categories & skills).</p>}
      {skills.data?.items.map((s) => (
        <label key={s.id} className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={selected.includes(s.id)} onChange={(e) => setSelected((all) => (e.target.checked ? [...all, s.id] : all.filter((x) => x !== s.id)))} />
          {s.name}
        </label>
      ))}
      <Button variant="primary" loading={save.isPending} onClick={() => save.mutate(undefined)}>
        Save skills
      </Button>
    </div>
  );
}

function AvailabilityTab({ tech }: { tech: TechnicianOut }) {
  const query = useOrgQuery(["technician", tech.id, "availability"], () => api<{ intervals: Window[] }>(`/technicians/${tech.id}/availability`));
  return (
    <QueryBoundary query={query} skeleton={<CardSkeleton lines={5} />}>
      {(data) => <AvailabilityForm tech={tech} initial={data.intervals} />}
    </QueryBoundary>
  );
}

function AvailabilityForm({ tech, initial }: { tech: TechnicianOut; initial: Window[] }) {
  const [rows, setRows] = useState<Window[]>(() => initial.map((i) => ({ ...i, start_time: hhmm(i.start_time), end_time: hhmm(i.end_time) })));
  const invalid = rows.some((r) => !r.start_time || !r.end_time || r.end_time <= r.start_time);
  const save = useSave({ fn: () => api(`/technicians/${tech.id}/availability`, { method: "PUT", body: { intervals: rows } }), success: "Availability saved" });
  const patch = (i: number, p: Partial<Window>) => setRows((all) => all.map((r, x) => (x === i ? { ...r, ...p } : r)));
  return (
        <div className="space-y-3">
          {DAYS.map((day, weekday) => (
            <div key={day} className="grid items-start gap-2 sm:grid-cols-[100px_1fr]">
              <span className="pt-2 text-sm font-medium">{day}</span>
              <div className="space-y-2">
                {rows.every((r) => r.weekday !== weekday) && <p className="pt-2 text-sm text-muted">Not available</p>}
                {rows.map((r, i) =>
                  r.weekday !== weekday ? null : (
                    <div key={i} className="flex flex-wrap items-center gap-2">
                      <Input type="time" aria-label={`${day} from`} value={r.start_time} onChange={(e) => patch(i, { start_time: e.target.value })} className="w-32" />
                      <span className="text-muted">to</span>
                      <Input type="time" aria-label={`${day} to`} value={r.end_time} onChange={(e) => patch(i, { end_time: e.target.value })} className="w-32" />
                      <Button variant="ghost" size="icon" aria-label={`Remove ${day} interval`} onClick={() => setRows((all) => all.filter((_, x) => x !== i))}>
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </div>
                  ),
                )}
                <Button size="sm" onClick={() => setRows((all) => [...all, { weekday, start_time: "09:00", end_time: "18:00" }])}>
                  <Plus className="size-4" aria-hidden /> Add
                </Button>
              </div>
            </div>
          ))}
          {invalid && <p role="alert" className="text-sm text-danger">Every interval must end after it starts.</p>}
          <Button variant="primary" loading={save.isPending} disabled={invalid} onClick={() => save.mutate(undefined)}>
            Save availability
          </Button>
        </div>
  );
}

function TimeOffTab({ tech }: { tech: TechnicianOut }) {
  const { timezone } = useSession();
  const query = useOrgQuery(["technician", tech.id, "time-off"], () => api<Page<TimeOffOut>>(`/technicians/${tech.id}/time-off`, { query: { page_size: 50 } }));
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [reason, setReason] = useState("");
  const [removing, setRemoving] = useState<TimeOffOut | null>(null);
  const add = useSave({
    fn: () => api(`/technicians/${tech.id}/time-off`, { body: { start_at: zonedLocalToUtcIso(start, timezone), end_at: zonedLocalToUtcIso(end, timezone), reason: reason.trim() || null } }),
    success: "Time off added",
    onDone: () => (setStart(""), setEnd(""), setReason("")),
  });
  const remove = useSave({ fn: (id: string) => api(`/technicians/${tech.id}/time-off/${id}`, { method: "DELETE" }), success: "Time off removed" });
  const valid = start && end && end > start;
  return (
    <div className="space-y-4">
      <form
        className="grid gap-3 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (valid && !add.isPending) add.mutate(undefined);
        }}
      >
        <FormField label="From" hint={`${timezone} time`}>
          <Input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} />
        </FormField>
        <FormField label="Until" error={start && end && end <= start ? "Must be after the start" : undefined}>
          <Input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} />
        </FormField>
        <div className="sm:col-span-2">
          <FormField label="Reason (optional)">
            <Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={255} />
          </FormField>
        </div>
        <div>
          <Button type="submit" variant="primary" loading={add.isPending} disabled={!valid}>
            Add time off
          </Button>
        </div>
      </form>
      <QueryBoundary query={query} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title="No time off recorded" />}>
        {(d) => (
          <ul className="divide-y divide-border rounded-[8px] border border-border">
            {d.items.map((t) => (
              <li key={t.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                <span className="min-w-0">
                  <DateTime value={t.start_at} /> – <DateTime value={t.end_at} />
                  {t.reason && <span className="block truncate text-xs text-muted">{t.reason}</span>}
                </span>
                <Button variant="ghost" size="icon" aria-label="Remove time off" onClick={() => setRemoving(t)}>
                  <Trash2 className="size-4" aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </QueryBoundary>
      {removing && (
        <ConfirmDialog open onOpenChange={(o) => !o && setRemoving(null)} title="Remove time off" confirmLabel="Remove" destructive onConfirm={() => remove.mutateAsync(removing.id)} />
      )}
    </div>
  );
}

function TechnicianDialog({ tech, onClose }: { tech: TechnicianOut; onClose: () => void }) {
  const [tab, setTab] = useState<"skills" | "availability" | "time-off">("skills");
  const setActive = useSave({
    fn: (active: boolean) => api(`/technicians/${tech.id}`, { method: "PATCH", body: { is_active: active } }),
    success: "Technician updated",
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent side="right" className="max-w-xl" title={tech.full_name} description={tech.email}>
        <div className="space-y-4">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={tech.is_active} disabled={setActive.isPending} onChange={(e) => setActive.mutate(e.target.checked)} />
            Active (can be assigned visits)
          </label>
          <div role="tablist" aria-label="Technician settings" className="flex gap-1 border-b border-border">
            {(["skills", "availability", "time-off"] as const).map((t) => (
              <button
                key={t}
                role="tab"
                aria-selected={tab === t}
                onClick={() => setTab(t)}
                className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === t ? "border-accent font-medium text-accent" : "border-transparent text-muted hover:text-foreground"}`}
              >
                {t === "skills" ? "Skills" : t === "availability" ? "Weekly availability" : "Time off"}
              </button>
            ))}
          </div>
          <div role="tabpanel">
            {tab === "skills" && <SkillsTab tech={tech} />}
            {tab === "availability" && <AvailabilityTab tech={tech} />}
            {tab === "time-off" && <TimeOffTab tech={tech} />}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function CreateDialog({ existing, onClose }: { existing: Set<string>; onClose: () => void }) {
  const members = useOrgQuery(["members", "TECHNICIAN"], () => api<Page<MemberOut>>("/members", { query: { role: "TECHNICIAN", page_size: 100 } }));
  const [userId, setUserId] = useState("");
  const [phone, setPhone] = useState("");
  const create = useSave({
    fn: () => api("/technicians", { body: { user_id: userId, phone: phone.trim() || null } }),
    success: "Technician profile created",
    onDone: onClose,
  });
  const options = (members.data?.items ?? []).filter((m) => !existing.has(m.user_id));
  return (
    <Dialog open onOpenChange={(o) => !o && !create.isPending && onClose()}>
      <DialogContent title="New technician" description="Pick a member with the Technician role (add one in Staff & roles first).">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (userId && !create.isPending) create.mutate(undefined);
          }}
        >
          <FormField label="Member" required>
            <Select value={userId} onChange={(e) => setUserId(e.target.value)}>
              <option value="">Select…</option>
              {options.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.full_name} ({m.email})
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Phone">
            <Input value={phone} onChange={(e) => setPhone(e.target.value)} />
          </FormField>
          <DialogFooter>
            <Button onClick={onClose} disabled={create.isPending}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={create.isPending} disabled={!userId}>
              Create
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export default function TechniciansPage() {
  const techs = useTechnicians(false);
  const [open, setOpen] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const current = techs.data?.items.find((t) => t.id === open);
  return (
    <>
      <PageHeader
        title="Technicians"
        description="Skills, weekly availability and time off drive eligibility when assigning visits."
        actions={
          <Button variant="primary" onClick={() => setCreating(true)}>
            <Plus className="size-4" aria-hidden /> New technician
          </Button>
        }
      />
      <Card>
        <QueryBoundary query={techs} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title="No technicians yet" />}>
          {(d) => (
            <ul className="divide-y divide-border">
              {d.items.map((t) => (
                <li key={t.id}>
                  <button type="button" onClick={() => setOpen(t.id)} className="flex w-full flex-wrap items-center justify-between gap-3 px-4 py-3 text-left hover:bg-surface-muted">
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium">{t.full_name}</span>
                      <span className="block truncate text-xs text-muted">{t.email}</span>
                    </span>
                    <span className="flex flex-wrap items-center gap-1.5">
                      {t.skills.map((s) => (
                        <Pill key={s.id} tone="neutral">
                          {s.name}
                        </Pill>
                      ))}
                      <Pill tone={t.is_active ? "success" : "neutral"}>{t.is_active ? "Active" : "Inactive"}</Pill>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </QueryBoundary>
      </Card>
      {current && <TechnicianDialog tech={current} onClose={() => setOpen(null)} />}
      {creating && <CreateDialog existing={new Set(techs.data?.items.map((t) => t.user_id))} onClose={() => setCreating(false)} />}
    </>
  );
}
