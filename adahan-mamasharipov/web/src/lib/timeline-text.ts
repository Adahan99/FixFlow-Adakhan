import { STATUS_META } from "@/components/app/badges";
import { formatDateTime, formatMoney } from "@/lib/format";
import type { RequestStatus } from "@/lib/types";

const ISO = /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})/g;
const UPPER_TOKEN = /[A-Z][A-Z_]{3,}/g;

/**
 * Timeline entries (COMM-07) arrive as machine-ish text from the API. For people we show instants
 * in the organization timezone, amounts as KGS and statuses by their label.
 */
export function prettifySummary(text: string, timeZone: string, currency = "KGS"): string {
  return text
    .replace(/^(?:-|None)\s*(?:->|→)\s*(\w+)/, "Created as $1")
    .replace(/\s->\s/g, " → ")
    .replace(ISO, (iso) => formatDateTime(iso, timeZone))
    .replace(/(\d+) tyiyn\b/g, (_m, n: string) => formatMoney(Number(n), currency))
    .replace(UPPER_TOKEN, (token) => (token in STATUS_META ? STATUS_META[token as RequestStatus].label : token));
}
