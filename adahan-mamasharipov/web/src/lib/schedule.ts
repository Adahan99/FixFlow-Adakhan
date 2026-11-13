// Pure helpers for the schedule timeline (SCHED-07). All wall-clock math is done in the
// organization's IANA timezone, never the browser's.

export function localParts(iso: string, timeZone: string): { date: string; minutes: number } {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(iso));
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "00";
  return { date: `${get("year")}-${get("month")}-${get("day")}`, minutes: Number(get("hour")) * 60 + Number(get("minute")) };
}

const DAY_MS = 86_400_000;

export function dayIndex(date: string): number {
  const [y, m, d] = date.split("-").map(Number);
  return Math.round(Date.UTC(y, m - 1, d) / DAY_MS);
}

export function addDays(date: string, n: number): string {
  const [y, m, d] = date.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
}

/** Minutes of `iso` relative to local midnight of `date` (can be negative or above 1440). */
export function minutesFromDayStart(iso: string, timeZone: string, date: string): number {
  const p = localParts(iso, timeZone);
  return (dayIndex(p.date) - dayIndex(date)) * 1440 + p.minutes;
}

/**
 * Horizontal placement of [start, end) on one day's axis [fromMinute, toMinute], in percent.
 * Returns null when the interval does not intersect the visible range.
 */
export function blockPosition(
  startIso: string,
  endIso: string,
  timeZone: string,
  date: string,
  fromMinute: number,
  toMinute: number,
): { left: number; width: number } | null {
  const start = Math.max(minutesFromDayStart(startIso, timeZone, date), fromMinute);
  const end = Math.min(minutesFromDayStart(endIso, timeZone, date), toMinute);
  if (end <= start) return null;
  const span = toMinute - fromMinute;
  return { left: ((start - fromMinute) / span) * 100, width: ((end - start) / span) * 100 };
}

/** Does [start, end) touch the local calendar day `date`? */
export function overlapsDay(startIso: string, endIso: string, timeZone: string, date: string): boolean {
  const start = minutesFromDayStart(startIso, timeZone, date);
  const end = minutesFromDayStart(endIso, timeZone, date);
  return end > 0 && start < 1440;
}

/**
 * Suggested visit window for the assign sheet: 09:00-11:00 of the next working morning
 * (today if it is still before 09:00), skipping weekends. Returned as `datetime-local` values in
 * the organization timezone; the dispatcher can change both ends.
 */
export function defaultVisitWindow(now: Date, timeZone: string, durationMinutes = 120): { start: string; end: string } {
  const { date, minutes } = localParts(now.toISOString(), timeZone);
  let day = minutes < 9 * 60 ? date : addDays(date, 1);
  for (;;) {
    const weekday = new Date(`${day}T00:00:00Z`).getUTCDay(); // 0 = Sunday, 6 = Saturday
    if (weekday !== 0 && weekday !== 6) break;
    day = addDays(day, 1);
  }
  const endMinutes = 9 * 60 + durationMinutes;
  const hh = String(Math.floor(endMinutes / 60)).padStart(2, "0");
  const mm = String(endMinutes % 60).padStart(2, "0");
  return { start: `${day}T09:00`, end: `${day}T${hh}:${mm}` };
}
