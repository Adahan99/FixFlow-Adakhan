"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  CalendarClock,
  CheckCircle2,
  CircleDot,
  FileImage,
  MessageSquare,
  Package,
  Receipt,
  Star,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { DateTime } from "@/components/app/format-components";
import { FormField } from "@/components/app/form-field";
import { QueryBoundary, EmptyState, CardSkeleton } from "@/components/app/states";
import { useOrgQuery, useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/input";
import { api, describeError } from "@/lib/api";
import { prettifySummary } from "@/lib/timeline-text";
import type { FileOut, NoteOut, RequestDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

interface TimelineItem {
  at: string;
  kind: string;
  summary: string;
  ref_id: string | null;
}

const KIND_ICON: Record<string, LucideIcon> = {
  REQUEST_CREATED: CircleDot,
  STATUS_CHANGED: CheckCircle2,
  ASSIGNMENT: CalendarClock,
  ESTIMATE_SUBMITTED: Receipt,
  ESTIMATE_DECIDED: Receipt,
  NOTE: MessageSquare,
  MATERIAL_USED: Package,
  FILE_ADDED: FileImage,
  FEEDBACK: Star,
};

/** COMM-07: one merged, role-filtered history of everything that happened to the request. */
export function useTimeline(requestId: string) {
  return useOrgQuery(["request", requestId, "timeline"], () => api<TimelineItem[]>(`/requests/${requestId}/timeline`));
}

export function TimelinePanel({ requestId }: { requestId: string }) {
  const { timezone } = useSession();
  const query = useTimeline(requestId);
  return (
    <Card>
      <CardHeader title="Timeline" />
      <QueryBoundary
        query={query}
        skeleton={<CardSkeleton lines={4} />}
        isEmpty={(d) => d.length === 0}
        empty={<EmptyState title="No activity yet" />}
      >
        {(items) => (
          <ol className="space-y-4 p-4">
            {[...items].reverse().map((item, i) => {
              const Icon = KIND_ICON[item.kind] ?? Bell;
              return (
                <li key={`${item.at}-${i}`} className="flex gap-3">
                  <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-neutral-soft text-muted">
                    <Icon className="size-3.5" aria-hidden />
                  </span>
                  <div className="min-w-0">
                    <p className="break-words text-sm">{prettifySummary(item.summary, timezone)}</p>
                    <p className="text-xs text-muted">
                      <DateTime value={item.at} />
                    </p>
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </QueryBoundary>
    </Card>
  );
}

export function NotesPanel({ request }: { request: RequestDetail }) {
  const { orgId, role, session } = useSession();
  const client = useQueryClient();
  const staff = role !== "CUSTOMER";
  const [body, setBody] = useState("");
  const [visibility, setVisibility] = useState<"PUBLIC" | "INTERNAL">("PUBLIC");
  const send = useMutation({
    mutationFn: () =>
      api<NoteOut>(`/requests/${request.id}/notes`, {
        body: { client_command_id: crypto.randomUUID(), visibility: staff ? visibility : "PUBLIC", body: body.trim() },
      }),
    onSuccess: () => {
      setBody("");
      toast.success("Message posted");
      void client.invalidateQueries({ queryKey: [orgId, "request", request.id] });
    },
    onError: (e) => toast.error(describeError(e)),
  });
  const author = (n: NoteOut) =>
    n.author_id === session.user.id ? "You" : n.author_id === request.customer_id ? (request.customer_name ?? "Customer") : "Team member";

  return (
    <Card>
      <CardHeader title={staff ? "Notes" : "Messages"} />
      <CardBody className="space-y-4">
        {request.notes.length === 0 ? (
          <p className="text-sm text-muted">No messages yet.</p>
        ) : (
          <ul className="space-y-3">
            {request.notes.map((n) => (
              <li
                key={n.id}
                className={cn(
                  "rounded-[6px] border px-3 py-2",
                  n.visibility === "INTERNAL" ? "border-warning/40 bg-warning-soft" : "border-border bg-surface-muted",
                )}
              >
                <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
                  <span className="font-medium text-foreground">{author(n)}</span>
                  {n.visibility === "INTERNAL" && <span className="font-medium text-warning">Internal</span>}
                  <DateTime value={n.created_at} />
                </p>
                <p className="mt-1 whitespace-pre-wrap break-words text-sm">{n.body}</p>
              </li>
            ))}
          </ul>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (body.trim() && !send.isPending) send.mutate();
          }}
          className="space-y-2"
        >
          <FormField label={staff ? "Add a note" : "Send a message"}>
            <Textarea value={body} onChange={(e) => setBody(e.target.value)} rows={3} maxLength={4000} />
          </FormField>
          <div className="flex flex-wrap items-center justify-between gap-2">
            {staff ? (
              <div role="radiogroup" aria-label="Visibility" className="inline-flex rounded-[6px] border border-border-strong p-0.5">
                {(["PUBLIC", "INTERNAL"] as const).map((v) => (
                  <button
                    key={v}
                    type="button"
                    role="radio"
                    aria-checked={visibility === v}
                    onClick={() => setVisibility(v)}
                    className={cn(
                      "rounded-[4px] px-3 py-1 text-xs font-medium",
                      visibility === v ? "bg-accent text-accent-foreground" : "text-muted hover:text-foreground",
                    )}
                  >
                    {v === "PUBLIC" ? "Public (customer sees)" : "Internal"}
                  </button>
                ))}
              </div>
            ) : (
              <span />
            )}
            <Button type="submit" variant="primary" size="sm" loading={send.isPending} disabled={!body.trim()}>
              Post
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}

function Photo({ file, label }: { file: FileOut; label: string }) {
  const [open, setOpen] = useState(false);
  const src = `/api/bff/files/${file.id}`;
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="aspect-square overflow-hidden rounded-[6px] border border-border"
        aria-label={`Open ${label}`}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt={label} loading="lazy" className="size-full object-cover" />
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent title={label} className="max-w-3xl">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={src} alt={label} className="mx-auto max-h-[70vh] rounded-[6px]" />
        </DialogContent>
      </Dialog>
    </>
  );
}

export function PhotosPanel({ request }: { request: RequestDetail }) {
  const requestPhotos = request.files.filter((f) => f.kind === "REQUEST_IMAGE");
  const completion = request.files.filter((f) => f.kind === "COMPLETION_PHOTO");
  if (requestPhotos.length === 0 && completion.length === 0) return null;
  return (
    <Card>
      <CardHeader title="Photos" />
      <CardBody className="space-y-4">
        {requestPhotos.length > 0 && (
          <section aria-label="Photos from the customer">
            <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Reported problem</h3>
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
              {requestPhotos.map((f, i) => (
                <Photo key={f.id} file={f} label={`Reported problem photo ${i + 1}`} />
              ))}
            </div>
          </section>
        )}
        {completion.length > 0 && (
          <section aria-label="Completion photos">
            <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Completed work</h3>
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
              {completion.map((f, i) => (
                <Photo key={f.id} file={f} label={`Completion photo ${i + 1}`} />
              ))}
            </div>
          </section>
        )}
      </CardBody>
    </Card>
  );
}

/** FEED-01: the customer rates a CLOSED request once; the server rejects a second rating. */
export function FeedbackPanel({ request }: { request: RequestDetail }) {
  const { orgId } = useSession();
  const client = useQueryClient();
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [done, setDone] = useState(false);
  const submit = useMutation({
    mutationFn: () => api(`/requests/${request.id}/feedback`, { body: { rating, comment: comment.trim() || null } }),
    onSuccess: () => {
      setDone(true);
      toast.success("Thank you for your feedback");
      void client.invalidateQueries({ queryKey: [orgId, "request", request.id] });
    },
    onError: (e) => {
      if (e instanceof Error && "status" in e && (e as { status: number }).status === 409) setDone(true);
      toast.error(describeError(e));
    },
  });
  return (
    <Card>
      <CardHeader title="How did we do?" />
      <CardBody>
        {done ? (
          <p className="text-sm text-muted">Your feedback is recorded.</p>
        ) : (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (rating && !submit.isPending) submit.mutate();
            }}
          >
            <div role="radiogroup" aria-label="Rating from 1 to 5" className="flex gap-1">
              {[1, 2, 3, 4, 5].map((n) => (
                <button
                  key={n}
                  type="button"
                  role="radio"
                  aria-checked={rating === n}
                  aria-label={`${n} star${n > 1 ? "s" : ""}`}
                  onClick={() => setRating(n)}
                  className="rounded-[6px] p-1"
                >
                  <Star className={cn("size-6", n <= rating ? "fill-warning text-warning" : "text-muted")} aria-hidden />
                </button>
              ))}
            </div>
            <FormField label="Comment (optional)">
              <Textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={2} maxLength={1000} />
            </FormField>
            <Button type="submit" variant="primary" size="sm" loading={submit.isPending} disabled={!rating}>
              Send feedback
            </Button>
          </form>
        )}
      </CardBody>
    </Card>
  );
}
