"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Sparkles, UserCheck, UserX } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { FormField } from "@/components/app/form-field";
import { QueryBoundary, EmptyState } from "@/components/app/states";
import { useOrgQuery, useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input, Textarea } from "@/components/ui/input";
import { api, ApiError, describeError } from "@/lib/api";
import { formatDuration, zonedLocalToUtcIso } from "@/lib/format";
import { defaultVisitWindow } from "@/lib/schedule";
import { bestMatch, rankCandidates } from "@/lib/smart-assign";
import type { Candidate, Page, RequestDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Slide-over to assign (or reschedule) a visit: time picker + ranked candidates (SCHED-02..05). */
export function AssignSheet({
  request,
  open,
  onOpenChange,
}: {
  request: RequestDetail;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { orgId, timezone } = useSession();
  const client = useQueryClient();
  const current = request.assignments.find((a) => !["DECLINED", "CANCELED", "COMPLETED"].includes(a.status));
  const rescheduling = Boolean(current);

  const [initial] = useState(() => defaultVisitWindow(new Date(), timezone));
  const [start, setStart] = useState(initial.start);
  const [end, setEnd] = useState(initial.end);
  const [selected, setSelected] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [conflict, setConflict] = useState<string | null>(null);
  // One key per intent: a retry after a network error replays the same command (API-04).
  const [idemKey, setIdemKey] = useState(() => crypto.randomUUID());

  const window = useMemo(() => {
    try {
      const s = zonedLocalToUtcIso(start, timezone);
      const e = zonedLocalToUtcIso(end, timezone);
      return e > s ? { start_at: s, end_at: e } : null;
    } catch {
      return null;
    }
  }, [start, end, timezone]);

  const candidates = useOrgQuery(
    ["request", request.id, "candidates", window],
    (signal) => api<Page<Candidate>>(`/requests/${request.id}/candidates`, { query: { ...window!, page_size: 100 }, signal }),
    { enabled: open && window !== null },
  );
  const ranked = useMemo(
    () => rankCandidates(candidates.data?.items ?? [], { priority: request.priority, slaStatus: request.sla.status }),
    [candidates.data, request.priority, request.sla.status],
  );
  const best = bestMatch(ranked);

  const assign = useMutation({
    mutationFn: (technicianId: string) =>
      current
        ? api(`/assignments/${current.id}/reschedule`, {
            body: { technician_profile_id: technicianId, ...window, reason: reason.trim() || null },
            headers: { "Idempotency-Key": idemKey },
          })
        : api("/assignments", {
            body: { service_request_id: request.id, technician_profile_id: technicianId, ...window },
            headers: { "Idempotency-Key": idemKey },
          }),
    onSuccess: () => {
      toast.success(rescheduling ? "Visit rescheduled" : "Technician assigned");
      void client.invalidateQueries({ queryKey: [orgId] });
      setIdemKey(crypto.randomUUID());
      onOpenChange(false);
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        setConflict(error.message); // e.g. the technician is already booked in that slot
        setIdemKey(crypto.randomUUID()); // the next attempt is a new intent
        void candidates.refetch();
      } else {
        toast.error(describeError(error));
      }
    },
  });
  const canSubmit = Boolean(window && selected) && (!rescheduling || reason.trim().length > 0);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        side="right"
        className="max-w-xl"
        title={rescheduling ? "Reschedule visit" : "Assign technician"}
        description="Pick the visit window, then a technician. Unsuitable technicians are listed with the reason."
      >
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label="Visit starts" hint={`${timezone} time`}>
              <Input type="datetime-local" value={start} onChange={(e) => (setStart(e.target.value), setConflict(null))} />
            </FormField>
            <FormField label="Visit ends" error={window ? undefined : "End must be after the start"}>
              <Input type="datetime-local" value={end} onChange={(e) => (setEnd(e.target.value), setConflict(null))} />
            </FormField>
          </div>
          {rescheduling && (
            <FormField label="Reason for rescheduling" required>
              <Textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
            </FormField>
          )}
          {conflict && (
            <p role="alert" className="rounded-[6px] bg-danger-soft px-3 py-2 text-sm text-danger">
              {conflict}
            </p>
          )}

          {best && (
            <div className="rounded-[8px] border border-accent/40 bg-accent-soft p-3">
              <p className="flex items-center gap-1.5 text-sm font-semibold text-accent">
                <Sparkles className="size-4" aria-hidden /> Best match: {best.candidate.full_name}
              </p>
              <p className="mt-1 text-xs text-muted">Why: {best.explanation.join(", ")}.</p>
              <Button
                variant="primary"
                size="sm"
                className="mt-2"
                disabled={rescheduling && !reason.trim()}
                loading={assign.isPending && selected === best.candidate.technician_profile_id}
                onClick={() => {
                  setSelected(best.candidate.technician_profile_id);
                  assign.mutate(best.candidate.technician_profile_id);
                }}
              >
                Assign best match
              </Button>
            </div>
          )}

          <QueryBoundary
            query={candidates}
            isEmpty={(d) => d.items.length === 0}
            empty={<EmptyState title="No technicians found" description="Add technicians in Administration." />}
          >
            {() => (
              <ul className="space-y-2" aria-label="Candidates">
                {ranked.map(({ candidate: c }) => (
                  <li key={c.technician_profile_id}>
                    <label
                      className={cn(
                        "flex cursor-pointer items-start gap-3 rounded-[8px] border p-3",
                        selected === c.technician_profile_id ? "border-accent bg-accent-soft" : "border-border",
                        !c.eligible && "cursor-not-allowed opacity-60",
                      )}
                    >
                      <input
                        type="radio"
                        name="technician"
                        className="mt-1"
                        disabled={!c.eligible}
                        checked={selected === c.technician_profile_id}
                        onChange={() => setSelected(c.technician_profile_id)}
                      />
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-1.5 text-sm font-medium">
                          {c.eligible ? (
                            <UserCheck className="size-4 text-success" aria-hidden />
                          ) : (
                            <UserX className="size-4 text-muted" aria-hidden />
                          )}
                          <span className="truncate">{c.full_name}</span>
                          <span className="num ml-auto shrink-0 text-xs font-normal text-muted">
                            Load {formatDuration(c.load_minutes)}
                          </span>
                        </span>
                        {c.eligible ? (
                          <span className="text-xs text-success">Available for this slot</span>
                        ) : (
                          <span className="block text-xs text-muted">{c.reasons.join("; ") || "Not eligible"}</span>
                        )}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            )}
          </QueryBoundary>

          <div className="flex justify-end gap-2 border-t border-border pt-4">
            <Button onClick={() => onOpenChange(false)} disabled={assign.isPending}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!canSubmit}
              loading={assign.isPending}
              onClick={() => selected && assign.mutate(selected)}
            >
              {rescheduling ? "Reschedule" : "Assign"}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
