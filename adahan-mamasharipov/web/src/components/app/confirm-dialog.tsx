"use client";

import { useState } from "react";
import { toast } from "sonner";
import { FormField } from "@/components/app/form-field";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/input";
import { describeError } from "@/lib/api";

/**
 * Confirmation for destructive or reason-requiring actions. With `reason` the confirm button stays
 * disabled until a reason of the required length is typed; the typed text survives a failed call.
 */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel = "Confirm",
  destructive = false,
  reason,
  onConfirm,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  confirmLabel?: string;
  destructive?: boolean;
  reason?: { label: string; required?: boolean; minLength?: number; hint?: string };
  onConfirm: (reason: string) => Promise<unknown>;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const min = reason?.required === false ? 0 : (reason?.minLength ?? 1);
  const valid = !reason || text.trim().length >= min;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !valid) return;
    setBusy(true);
    try {
      await onConfirm(text.trim());
      setText("");
      onOpenChange(false);
    } catch (error) {
      toast.error(describeError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !busy && onOpenChange(next)}>
      <DialogContent title={title} description={description}>
        <form onSubmit={submit}>
          {reason && (
            <FormField label={reason.label} hint={reason.hint} required={reason.required !== false}>
              <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} autoFocus />
            </FormField>
          )}
          <DialogFooter>
            <Button variant="secondary" onClick={() => onOpenChange(false)} disabled={busy}>
              Cancel
            </Button>
            <Button type="submit" variant={destructive ? "danger" : "primary"} loading={busy} disabled={!valid}>
              {confirmLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
