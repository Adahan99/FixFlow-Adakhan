"use client";

import { useSession } from "@/components/providers";
import { Tip } from "@/components/ui/tooltip";
import { formatDate, formatDateTime, formatFull, formatMoney } from "@/lib/format";

/** Integer tyiyn in, currency string out (money is never stored as a float). */
export function Money({ tyiyn, currency = "KGS" }: { tyiyn: number; currency?: string }) {
  return <span className="num whitespace-nowrap">{formatMoney(tyiyn, currency)}</span>;
}

/** Always rendered in the organization's timezone; the tooltip carries the full date and zone. */
export function DateTime({ value, dateOnly = false }: { value: string | null | undefined; dateOnly?: boolean }) {
  const { timezone } = useSession();
  if (!value) return <span className="text-muted">—</span>;
  const text = dateOnly ? formatDate(value, timezone) : formatDateTime(value, timezone);
  return (
    <Tip label={formatFull(value, timezone)}>
      <time dateTime={value} className="num whitespace-nowrap">
        {text}
      </time>
    </Tip>
  );
}

/** Truncates long text to one line and exposes the full value on hover/focus. */
export function Truncate({ text, className = "" }: { text: string; className?: string }) {
  return (
    <Tip label={text}>
      <span tabIndex={0} className={`block truncate ${className}`}>
        {text}
      </span>
    </Tip>
  );
}
