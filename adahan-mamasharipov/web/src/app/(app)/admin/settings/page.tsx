"use client";

import { Plus, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { DateTime } from "@/components/app/format-components";
import { FormField } from "@/components/app/form-field";
import { PageHeader } from "@/components/app/page-header";
import { CardSkeleton, EmptyState, QueryBoundary } from "@/components/app/states";
import { useOrgQuery } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { api, fieldErrors } from "@/lib/api";
import { useSave } from "@/lib/mutations";
import type { HolidayOut, OrganizationOut, Page } from "@/lib/types";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

interface Interval {
  weekday: number;
  open_time: string;
  close_time: string;
}
const trim = (t: string) => t.slice(0, 5);

function OrganizationCard() {
  const org = useOrgQuery(["organization"], () => api<OrganizationOut>("/organization"));
  return (
    <Card>
      <CardHeader title="Organization" />
      <QueryBoundary query={org} skeleton={<CardSkeleton />}>
        {(data) => <OrganizationForm initial={data} />}
      </QueryBoundary>
    </Card>
  );
}

function OrganizationForm({ initial }: { initial: OrganizationOut }) {
  const [name, setName] = useState(initial.name);
  const [timezone, setTimezone] = useState(initial.timezone);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const zones = useMemo(() => {
    const all = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.("timeZone") ?? [];
    return all.includes(timezone) || !timezone ? all : [timezone, ...all];
  }, [timezone]);
  const save = useSave({
    fn: () => api("/organization", { method: "PATCH", body: { name: name.trim(), timezone } }),
    success: "Organization saved",
    onDone: () => setErrors({}),
    onFail: (e) => {
      const mapped = fieldErrors(e);
      if (Object.keys(mapped).length) {
        setErrors(mapped);
        return true;
      }
    },
  });
  return (
          <CardBody>
            <form
              className="grid gap-4 sm:grid-cols-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (!save.isPending) save.mutate(undefined);
              }}
            >
              <FormField label="Name" required error={errors.name}>
                <Input value={name} onChange={(e) => setName(e.target.value)} />
              </FormField>
              <FormField label="Timezone" hint="All dates, SLA hours and reports use this zone." error={errors.timezone}>
                <Select value={timezone} onChange={(e) => setTimezone(e.target.value)}>
                  {zones.map((z) => (
                    <option key={z} value={z}>
                      {z}
                    </option>
                  ))}
                </Select>
              </FormField>
              <div className="sm:col-span-2">
                <Button type="submit" variant="primary" loading={save.isPending} disabled={!name.trim()}>
                  Save
                </Button>
              </div>
            </form>
          </CardBody>
  );
}

function WorkingHoursCard() {
  const query = useOrgQuery(["working-hours"], () => api<{ intervals: Interval[] }>("/organization/working-hours"));
  return (
    <Card>
      <CardHeader title="Working hours" />
      <CardBody className="space-y-4">
        <p className="text-sm text-muted">
          SLA deadlines count only these hours. Days without an interval are non-working. With no intervals the default Mon–Fri 09:00–18:00 applies.
        </p>
        <QueryBoundary query={query} skeleton={<CardSkeleton lines={5} />}>
          {(data) => <WorkingHoursForm initial={data.intervals} />}
        </QueryBoundary>
      </CardBody>
    </Card>
  );
}

const DEFAULT_ROWS: Interval[] = [0, 1, 2, 3, 4].map((weekday) => ({ weekday, open_time: "09:00", close_time: "18:00" }));

function WorkingHoursForm({ initial }: { initial: Interval[] }) {
  const notConfigured = initial.length === 0;
  // Nothing saved yet means the server uses Mon-Fri 09:00-18:00 (SLA-01); show exactly that.
  const [rows, setRows] = useState<Interval[]>(() =>
    notConfigured ? DEFAULT_ROWS : initial.map((i) => ({ ...i, open_time: trim(i.open_time), close_time: trim(i.close_time) })),
  );
  const invalid = rows.some((r) => !r.open_time || !r.close_time || r.close_time <= r.open_time);
  const save = useSave({
    fn: () => api("/organization/working-hours", { method: "PUT", body: { intervals: rows } }),
    success: "Working hours saved",
  });
  const patch = (index: number, p: Partial<Interval>) => setRows((all) => all.map((r, i) => (i === index ? { ...r, ...p } : r)));
  return (
            <div className="space-y-3">
              {DAYS.map((day, weekday) => {
                const items = rows.map((r, index) => ({ r, index })).filter((x) => x.r.weekday === weekday);
                return (
                  <div key={day} className="grid items-start gap-2 sm:grid-cols-[120px_1fr]">
                    <span className="pt-2 text-sm font-medium">{day}</span>
                    <div className="space-y-2">
                      {items.length === 0 && <p className="pt-2 text-sm text-muted">Closed</p>}
                      {items.map(({ r, index }) => (
                        <div key={index} className="flex flex-wrap items-center gap-2">
                          <Input type="time" aria-label={`${day} opens`} value={r.open_time} onChange={(e) => patch(index, { open_time: e.target.value })} className="w-32" />
                          <span className="text-muted">to</span>
                          <Input type="time" aria-label={`${day} closes`} value={r.close_time} onChange={(e) => patch(index, { close_time: e.target.value })} className="w-32" />
                          <Button variant="ghost" size="icon" aria-label={`Remove ${day} interval`} onClick={() => setRows((all) => all.filter((_, i) => i !== index))}>
                            <Trash2 className="size-4" aria-hidden />
                          </Button>
                        </div>
                      ))}
                      <Button size="sm" onClick={() => setRows((all) => [...all, { weekday, open_time: "09:00", close_time: "18:00" }])}>
                        <Plus className="size-4" aria-hidden /> Add interval
                      </Button>
                    </div>
                  </div>
                );
              })}
              {notConfigured && (
                <p className="text-xs text-muted">Not saved yet: these are the defaults the system currently uses. Save to make them explicit.</p>
              )}
              {invalid && <p role="alert" className="text-sm text-danger">Every interval must end after it starts.</p>}
              <Button variant="primary" loading={save.isPending} disabled={invalid} onClick={() => save.mutate(undefined)}>
                Save working hours
              </Button>
            </div>
  );
}

function HolidaysCard() {
  const query = useOrgQuery(["holidays"], () => api<Page<HolidayOut>>("/organization/holidays", { query: { page_size: 100 } }));
  const [date, setDate] = useState("");
  const [name, setName] = useState("");
  const [removing, setRemoving] = useState<HolidayOut | null>(null);
  const add = useSave({
    fn: () => api("/organization/holidays", { body: { holiday_date: date, name: name.trim() } }),
    success: "Holiday added",
    onDone: () => (setDate(""), setName("")),
  });
  const remove = useSave({ fn: (id: string) => api(`/organization/holidays/${id}`, { method: "DELETE" }), success: "Holiday removed" });
  return (
    <Card>
      <CardHeader title="Holidays" />
      <CardBody className="space-y-4">
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (date && name.trim() && !add.isPending) add.mutate(undefined);
          }}
        >
          <FormField label="Date">
            <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} className="w-44" />
          </FormField>
          <FormField label="Name">
            <Input value={name} onChange={(e) => setName(e.target.value)} maxLength={255} className="w-56" />
          </FormField>
          <Button type="submit" variant="primary" loading={add.isPending} disabled={!date || !name.trim()}>
            Add holiday
          </Button>
        </form>
        <QueryBoundary query={query} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title="No holidays configured" />}>
          {(d) => (
            <ul className="divide-y divide-border rounded-[8px] border border-border">
              {d.items.map((h) => (
                <li key={h.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                  <span>
                    <DateTime value={`${h.holiday_date}T00:00:00Z`} dateOnly /> · {h.name}
                  </span>
                  <Button variant="ghost" size="icon" aria-label={`Remove holiday ${h.name}`} onClick={() => setRemoving(h)}>
                    <Trash2 className="size-4" aria-hidden />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </QueryBoundary>
      </CardBody>
      {removing && (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setRemoving(null)}
          title="Remove holiday"
          description={`${removing.name} will count as a working day again. Existing SLA deadlines are not recalculated.`}
          confirmLabel="Remove"
          destructive
          onConfirm={() => remove.mutateAsync(removing.id)}
        />
      )}
    </Card>
  );
}

export default function SettingsPage() {
  return (
    <>
      <PageHeader title="Organization" description="Name, timezone, working hours and holidays. SLA clocks follow these settings." />
      <div className="space-y-6">
        <OrganizationCard />
        <WorkingHoursCard />
        <HolidaysCard />
      </div>
    </>
  );
}
