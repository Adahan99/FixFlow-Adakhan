import {
  Archive,
  Ban,
  CalendarClock,
  CheckCircle2,
  Inbox,
  ListChecks,
  OctagonAlert,
  PauseCircle,
  RotateCcw,
  UserCheck,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import { formatDuration } from "@/lib/format";
import type { Priority, RequestStatus, SlaOut } from "@/lib/types";
import { cn } from "@/lib/utils";

export type Tone = "neutral" | "info" | "success" | "warning" | "danger";

const TONE: Record<Tone, string> = {
  neutral: "bg-neutral-soft text-foreground",
  info: "bg-info-soft text-info",
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
  danger: "bg-danger-soft text-danger",
};

export function Pill({
  tone,
  icon: Icon,
  children,
  className,
}: {
  tone: Tone;
  icon?: LucideIcon;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex max-w-full items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium",
        TONE[tone],
        className,
      )}
    >
      {Icon && <Icon className="size-3.5 shrink-0" aria-hidden />}
      <span className="truncate">{children}</span>
    </span>
  );
}

/** The single status map: colour + icon + label, never colour alone. */
export const STATUS_META: Record<RequestStatus, { label: string; tone: Tone; icon: LucideIcon }> = {
  SUBMITTED: { label: "Submitted", tone: "neutral", icon: Inbox },
  TRIAGED: { label: "Triaged", tone: "neutral", icon: ListChecks },
  SCHEDULED: { label: "Scheduled", tone: "info", icon: CalendarClock },
  ACCEPTED: { label: "Accepted", tone: "info", icon: UserCheck },
  IN_PROGRESS: { label: "In progress", tone: "info", icon: Wrench },
  BLOCKED: { label: "Blocked", tone: "warning", icon: OctagonAlert },
  REOPENED: { label: "Reopened", tone: "warning", icon: RotateCcw },
  COMPLETED: { label: "Completed", tone: "success", icon: CheckCircle2 },
  CLOSED: { label: "Closed", tone: "neutral", icon: Archive },
  CANCELED: { label: "Canceled", tone: "danger", icon: Ban },
};

export function StatusBadge({ status }: { status: RequestStatus }) {
  const meta = STATUS_META[status];
  return (
    <Pill tone={meta.tone} icon={meta.icon}>
      {meta.label}
    </Pill>
  );
}

const PRIORITY_META: Record<Priority, { label: string; tone: Tone }> = {
  HIGH: { label: "High", tone: "danger" },
  NORMAL: { label: "Normal", tone: "neutral" },
  LOW: { label: "Low", tone: "neutral" },
};

export function PriorityBadge({ priority }: { priority: Priority }) {
  const meta = PRIORITY_META[priority];
  return (
    <Pill tone={meta.tone}>
      <span aria-hidden className="mr-0.5">
        {priority === "HIGH" ? "▲" : priority === "LOW" ? "▽" : "–"}
      </span>
      {meta.label}
    </Pill>
  );
}

export function slaText(sla: SlaOut): { text: string; tone: Tone } | null {
  const remaining = sla.remaining_minutes;
  switch (sla.status) {
    case "ON_TRACK":
      return { text: remaining == null ? "On track" : `${formatDuration(remaining)} left`, tone: "success" };
    case "AT_RISK":
      return { text: remaining == null ? "At risk" : `${formatDuration(remaining)} left`, tone: "warning" };
    case "OVERDUE":
      return {
        text: remaining == null ? "Overdue" : `Overdue by ${formatDuration(remaining)}`,
        tone: "danger",
      };
    case "PAUSED":
      return { text: "SLA paused", tone: "info" };
    case "MET":
      return { text: "SLA met", tone: "success" };
    case "BREACHED":
      return { text: "SLA breached", tone: "danger" };
    default:
      return null;
  }
}

export function SlaBadge({ sla }: { sla: SlaOut }) {
  const view = slaText(sla);
  if (!view) return <span className="text-muted">—</span>;
  const icon = sla.status === "PAUSED" ? PauseCircle : undefined;
  return (
    <Pill tone={view.tone} icon={icon} className="num">
      {view.text}
    </Pill>
  );
}
