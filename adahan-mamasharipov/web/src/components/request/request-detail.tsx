"use client";

import { ArrowLeft, Car } from "lucide-react";
import Link from "next/link";
import { PriorityBadge, SlaBadge, StatusBadge } from "@/components/app/badges";
import { DateTime } from "@/components/app/format-components";
import { PageHeader } from "@/components/app/page-header";
import { CardSkeleton, ErrorState } from "@/components/app/states";
import { useOrgQuery, useSession } from "@/components/providers";
import { ActionBar } from "@/components/request/actions";
import { EstimateCard } from "@/components/request/estimate-panel";
import { FeedbackPanel, NotesPanel, PhotosPanel, TimelinePanel, useTimeline } from "@/components/request/panels";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import { formatDuration } from "@/lib/format";
import type { RequestDetail } from "@/lib/types";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1 text-sm">
      <dt className="shrink-0 text-muted">{label}</dt>
      <dd className="min-w-0 break-words text-right">{children}</dd>
    </div>
  );
}

function SideCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader title={title} />
      <CardBody>
        <dl>{children}</dl>
      </CardBody>
    </Card>
  );
}

/**
 * One detail view for every role (the API already filters what each role may see).
 * Left: description, photos, timeline, notes. Right: status, SLA, assignment, estimate, place, requester.
 */
export function RequestDetailView({ requestId }: { requestId: string }) {
  const { role, session } = useSession();
  const staff = role !== "CUSTOMER";
  const query = useOrgQuery(["request", requestId], () => api<RequestDetail>(`/requests/${requestId}`));
  const timeline = useTimeline(requestId);
  const back = staff ? "/dispatcher/requests" : "/customer";

  if (query.isPending) return <CardSkeleton lines={8} />;
  if (query.isError) {
    const notFound = query.error instanceof ApiError && query.error.status === 404;
    return notFound ? (
      <Card>
        <ErrorState error={new ApiError(404, "NOT_FOUND", "This request does not exist or you cannot see it.", null, null)} />
      </Card>
    ) : (
      <Card>
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      </Card>
    );
  }
  const r = query.data;
  const activeVisit = r.assignments.find((a) => !["DECLINED", "CANCELED"].includes(a.status));
  const feedbackGiven = timeline.data?.some((t) => t.kind === "FEEDBACK") ?? false;

  return (
    <>
      <Link href={back} className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-foreground">
        <ArrowLeft className="size-4" aria-hidden /> Back to requests
      </Link>
      <PageHeader
        title={r.title}
        description={`#${r.id.slice(0, 8)} · ${r.category_name}`}
        actions={
          <>
            <StatusBadge status={r.status} />
            <PriorityBadge priority={r.priority} />
          </>
        }
      />
      {activeVisit?.en_route_at && ["SCHEDULED", "ACCEPTED"].includes(r.status) && (
        <p
          role="status"
          data-testid="en-route-banner"
          className="mb-4 flex items-center gap-2 rounded-[6px] bg-accent-soft px-3 py-2 text-sm"
        >
          <Car className="size-4 shrink-0" aria-hidden />
          <span>
            {activeVisit.technician_name ?? "The technician"} is on the way, arriving in about{" "}
            <strong>{activeVisit.eta_minutes} min</strong> (told you at <DateTime value={activeVisit.en_route_at} />).
          </span>
        </p>
      )}
      <div className="mb-6">
        <ActionBar request={r} />
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-6">
          <Card>
            <CardHeader title="Description" />
            <CardBody>
              <p className="whitespace-pre-wrap break-words text-sm">{r.description}</p>
              {(r.desired_window_start || r.desired_window_end) && (
                <p className="mt-3 text-xs text-muted">
                  Preferred visit: <DateTime value={r.desired_window_start} /> – <DateTime value={r.desired_window_end} />
                </p>
              )}
            </CardBody>
          </Card>
          <PhotosPanel request={r} />
          {!staff && r.status === "CLOSED" && !feedbackGiven && r.customer_id === session.user.id && <FeedbackPanel request={r} />}
          <TimelinePanel requestId={r.id} />
          <NotesPanel request={r} />
        </div>

        <div className="min-w-0 space-y-4">
          <SideCard title="Status">
            <Row label="Status">
              <StatusBadge status={r.status} />
            </Row>
            <Row label="Priority">
              <PriorityBadge priority={r.priority} />
            </Row>
            <Row label="Created">
              <DateTime value={r.created_at} />
            </Row>
          </SideCard>

          {staff && (
            <SideCard title="SLA">
              <Row label="Status">
                <SlaBadge sla={r.sla} />
              </Row>
              <Row label="Due">
                <DateTime value={r.sla.due_at} />
              </Row>
              <Row label="Budget">
                <span className="num">{formatDuration(r.sla.budget_minutes)} working time</span>
              </Row>
              {r.sla.escalated_at && (
                <Row label="Escalated">
                  <DateTime value={r.sla.escalated_at} />
                </Row>
              )}
            </SideCard>
          )}

          <SideCard title="Assignment">
            {activeVisit ? (
              <>
                <Row label="Technician">{activeVisit.technician_name ?? "—"}</Row>
                <Row label="Visit">
                  <DateTime value={activeVisit.start_at} />
                  <span className="block text-xs text-muted">until <DateTime value={activeVisit.end_at} /></span>
                </Row>
                <Row label="Visit status">{activeVisit.status.replace("_", " ").toLowerCase()}</Row>
              </>
            ) : (
              <p className="text-sm text-muted">No technician assigned yet.</p>
            )}
          </SideCard>

          <EstimateCard request={r} />

          <SideCard title="Property and equipment">
            <Row label="Property">{r.property_name}</Row>
            <Row label="Address">{r.property_address}</Row>
            <Row label="Equipment">{r.asset_name ?? "—"}</Row>
            {staff && r.property_contact_instructions && <Row label="Access">{r.property_contact_instructions}</Row>}
          </SideCard>

          {staff && (
            <SideCard title="Requester">
              <Row label="Customer">{r.customer_name ?? "—"}</Row>
              {r.duplicate_of_id && <Row label="Duplicate of">#{r.duplicate_of_id.slice(0, 8)}</Row>}
            </SideCard>
          )}
        </div>
      </div>
    </>
  );
}
