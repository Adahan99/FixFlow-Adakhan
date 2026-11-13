"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { Pill } from "@/components/app/badges";
import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { DataTable, type Column } from "@/components/app/data-table";
import { Truncate } from "@/components/app/format-components";
import { FormField } from "@/components/app/form-field";
import { FilterBar } from "@/components/app/filter-bar";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, QueryBoundary } from "@/components/app/states";
import { useOrgQuery, useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/input";
import { useUrlParams } from "@/hooks/use-url-params";
import { api, fieldErrors } from "@/lib/api";
import { useSave } from "@/lib/mutations";
import type { MemberOut, Page, Role } from "@/lib/types";

const ROLES: { value: Role; label: string }[] = [
  { value: "CUSTOMER", label: "Customer" },
  { value: "DISPATCHER", label: "Dispatcher" },
  { value: "TECHNICIAN", label: "Technician" },
  { value: "ORG_ADMIN", label: "Administrator" },
];

function AddMemberDialog({ onClose }: { onClose: () => void }) {
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<Role>("CUSTOMER");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const create = useSave({
    fn: () =>
      api("/members", { body: { email: email.trim(), full_name: fullName.trim() || null, role, password: password || null } }),
    success: "Member added",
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
      <DialogContent title="Add member" description="An existing account is linked to this organization; otherwise a new one is created.">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!create.isPending) create.mutate(undefined);
          }}
        >
          <FormField label="Email" required error={errors.email}>
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </FormField>
          <FormField label="Full name" hint="Needed for a new account." error={errors.full_name}>
            <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </FormField>
          <FormField label="Role" required>
            <Select value={role} onChange={(e) => setRole(e.target.value as Role)}>
              {ROLES.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Initial password" hint="For a new account (min. 12 characters). Leave empty for an existing user." error={errors.password}>
            <Input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </FormField>
          <DialogFooter>
            <Button onClick={onClose} disabled={create.isPending}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={create.isPending} disabled={!email.trim()}>
              Add member
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export default function StaffPage() {
  const { session } = useSession();
  const { get, set } = useUrlParams();
  const [adding, setAdding] = useState(false);
  const [toggling, setToggling] = useState<MemberOut | null>(null);
  const page = Math.max(1, Number(get("page")) || 1);
  const role = get("role");

  const query = useOrgQuery(["members", role, page], (signal) =>
    api<Page<MemberOut>>("/members", { query: { role, page, page_size: 20 }, signal }),
  );
  const changeRole = useSave({
    fn: ({ id, role: next }: { id: string; role: Role }) => api(`/members/${id}`, { method: "PATCH", body: { role: next } }),
    success: "Role updated",
  });
  const setActive = useSave({
    fn: ({ id, active }: { id: string; active: boolean }) => api(`/members/${id}`, { method: "PATCH", body: { is_active: active } }),
    success: (_r, v) => (v.active ? "Member activated" : "Member deactivated"),
  });

  const columns: Column<MemberOut>[] = [
    { id: "name", header: "Name", cell: ({ row }) => <Truncate text={row.original.full_name} className="font-medium" /> },
    { id: "email", header: "Email", cell: ({ row }) => <Truncate text={row.original.email} /> },
    {
      id: "role",
      header: "Role",
      cell: ({ row }) => (
        <Select
          aria-label={`Role of ${row.original.full_name}`}
          value={row.original.role}
          disabled={row.original.user_id === session.user.id}
          onChange={(e) => changeRole.mutate({ id: row.original.id, role: e.target.value as Role })}
          className="w-40"
        >
          {ROLES.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </Select>
      ),
    },
    {
      id: "status",
      header: "Status",
      cell: ({ row }) => <Pill tone={row.original.is_active ? "success" : "neutral"}>{row.original.is_active ? "Active" : "Inactive"}</Pill>,
    },
    {
      id: "actions",
      header: "",
      cell: ({ row }) =>
        row.original.user_id === session.user.id ? (
          <span className="text-xs text-muted">You</span>
        ) : (
          <Button size="sm" onClick={() => (row.original.is_active ? setToggling(row.original) : setActive.mutate({ id: row.original.id, active: true }))}>
            {row.original.is_active ? "Deactivate" : "Activate"}
          </Button>
        ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Staff & roles"
        description="Who can access this organization and with which role."
        actions={
          <Button variant="primary" onClick={() => setAdding(true)}>
            <Plus className="size-4" aria-hidden /> Add member
          </Button>
        }
      />
      <div className="space-y-4">
        <FilterBar showSearch={false} filters={[{ key: "role", label: "Role", options: ROLES }]} />
        <Card className="overflow-hidden">
          <QueryBoundary query={query} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title="No members found" />}>
            {(d) => (
              <DataTable
                data={d.items}
                columns={columns}
                total={d.total}
                page={d.page}
                pageSize={d.page_size}
                getRowId={(m) => m.id}
                fetching={query.isFetching}
                onPageChange={(p) => set({ page: p })}
              />
            )}
          </QueryBoundary>
        </Card>
      </div>
      {adding && <AddMemberDialog onClose={() => setAdding(false)} />}
      {toggling && (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setToggling(null)}
          title={`Deactivate ${toggling.full_name}?`}
          description="They lose access to this organization immediately and their sessions here stop working. History is kept."
          confirmLabel="Deactivate"
          destructive
          onConfirm={() => setActive.mutateAsync({ id: toggling.id, active: false })}
        />
      )}
    </>
  );
}
