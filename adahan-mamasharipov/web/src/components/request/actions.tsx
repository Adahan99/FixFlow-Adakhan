"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Pencil } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/app/confirm-dialog";
import { FormField } from "@/components/app/form-field";
import { useSession } from "@/components/providers";
import { AssignSheet } from "@/components/request/assign-sheet";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@/components/ui/dialog";
import { Select, Textarea } from "@/components/ui/input";
import { api, describeError } from "@/lib/api";
import { useCategories } from "@/lib/queries";
import type { AllowedAction, Priority, RequestDetail } from "@/lib/types";

const LABEL: Record<string, { label: string; destructive?: boolean; primary?: boolean; reasonLabel?: string }> = {
  triage: { label: "Mark as triaged", primary: true },
  retriage: { label: "Re-triage", primary: true },
  cancel: { label: "Cancel request", destructive: true, reasonLabel: "Reason for canceling" },
  unassign: { label: "Unassign", reasonLabel: "Reason for unassigning" },
  close: { label: "Close request", primary: true, reasonLabel: "Reason for closing" },
  reopen: { label: "Request rework", reasonLabel: "What needs to be redone?" },
};

/**
 * The action bar is built only from the server's `allowed_actions` (LIFE-09); the server checks
 * again on execution, so hiding a button is a convenience, never the protection.
 */
export function ActionBar({ request }: { request: RequestDetail }) {
  const { orgId, role } = useSession();
  const client = useQueryClient();
  const [pending, setPending] = useState<AllowedAction | null>(null);
  const [triageOpen, setTriageOpen] = useState(false);
  const [assignOpen, setAssignOpen] = useState(false);
  const staff = role !== "CUSTOMER";

  const transition = useMutation({
    mutationFn: ({ to, reason }: { to: string; reason?: string }) =>
      api(`/requests/${request.id}/transitions`, { body: { to_status: to, reason: reason || null } }),
    onSuccess: () => {
      toast.success("Request updated");
      void client.invalidateQueries({ queryKey: [orgId] });
    },
    onError: (e) => toast.error(describeError(e)),
  });

  const actions = request.allowed_actions.filter((a) => a.action !== "edit_triage" && LABEL[a.action]);
  const canEditTriage = request.allowed_actions.some((a) => a.action === "edit_triage");
  const canAssign = staff && (request.status === "TRIAGED" || request.status === "SCHEDULED" || request.status === "ACCEPTED");

  return (
    <div className="flex flex-wrap items-center gap-2">
      {canAssign && (
        <Button variant={request.status === "TRIAGED" ? "primary" : "secondary"} onClick={() => setAssignOpen(true)}>
          <CalendarPlus className="size-4" aria-hidden />
          {request.status === "TRIAGED" ? "Assign technician" : "Reschedule"}
        </Button>
      )}
      {actions.map((a) => {
        const meta = LABEL[a.action];
        const needsDialog = a.reason_required || meta.destructive;
        return (
          <Button
            key={`${a.action}-${a.to_status}`}
            variant={meta.destructive ? "secondary" : meta.primary && !canAssign ? "primary" : "secondary"}
            className={meta.destructive ? "text-danger" : undefined}
            loading={transition.isPending && transition.variables?.to === a.to_status}
            onClick={() => (needsDialog ? setPending(a) : transition.mutate({ to: a.to_status! }))}
          >
            {meta.label}
          </Button>
        );
      })}
      {canEditTriage && (
        <Button onClick={() => setTriageOpen(true)}>
          <Pencil className="size-4" aria-hidden /> Edit triage
        </Button>
      )}

      {pending && (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setPending(null)}
          title={LABEL[pending.action].label}
          description={LABEL[pending.action].destructive ? "This cannot be undone." : undefined}
          confirmLabel={LABEL[pending.action].label}
          destructive={LABEL[pending.action].destructive}
          reason={pending.reason_required ? { label: LABEL[pending.action].reasonLabel ?? "Reason", minLength: 3 } : undefined}
          onConfirm={(reason) => transition.mutateAsync({ to: pending.to_status!, reason })}
        />
      )}
      {triageOpen && <TriageDialog request={request} onClose={() => setTriageOpen(false)} />}
      {assignOpen && <AssignSheet request={request} open onOpenChange={setAssignOpen} />}
    </div>
  );
}

function TriageDialog({ request, onClose }: { request: RequestDetail; onClose: () => void }) {
  const { orgId } = useSession();
  const client = useQueryClient();
  const categories = useCategories();
  const [categoryId, setCategoryId] = useState(request.category_id);
  const [priority, setPriority] = useState<Priority>(request.priority);
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const changed = categoryId !== request.category_id || priority !== request.priority;

  const save = useMutation({
    mutationFn: () =>
      api(`/requests/${request.id}/triage`, {
        method: "PATCH",
        body: {
          category_id: categoryId !== request.category_id ? categoryId : null,
          priority: priority !== request.priority ? priority : null,
          reason: reason.trim() || null,
          note: note.trim() || null,
        },
      }),
    onSuccess: () => {
      toast.success("Triage saved");
      void client.invalidateQueries({ queryKey: [orgId] });
      onClose();
    },
    onError: (e) => toast.error(describeError(e)),
  });

  return (
    <Dialog open onOpenChange={(o) => !o && !save.isPending && onClose()}>
      <DialogContent title="Edit triage" description="Changing category or priority needs a reason and recalculates the SLA.">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!save.isPending) save.mutate();
          }}
        >
          <FormField label="Category">
            <Select value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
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
          {changed && (
            <FormField label="Reason for the change" required>
              <Textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
            </FormField>
          )}
          <FormField label="Internal note (optional)">
            <Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
          </FormField>
          <DialogFooter>
            <Button onClick={onClose} disabled={save.isPending}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={save.isPending} disabled={changed && !reason.trim()}>
              Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
