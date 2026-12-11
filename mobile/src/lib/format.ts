import type { Task, TaskStatus } from "./types";

// No Intl here on purpose: Hermes (the JS engine on Android) ships without parts of Intl,
// e.g. Intl.RelativeTimeFormat, and support varies by device. Plain JS works everywhere.

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const pad = (n: number) => String(n).padStart(2, "0");

/** "Sat, 28 Nov, 14:45" in the phone's local time (adds the year if it isn't this year). */
export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "No due date";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const year = d.getFullYear() !== new Date().getFullYear() ? ` ${d.getFullYear()}` : "";
  return `${DAYS[d.getDay()]}, ${d.getDate()} ${MONTHS[d.getMonth()]}${year}, ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function fmtMinutes(m: number | null | undefined): string {
  if (m == null) return "—";
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  const rest = m % 60;
  return rest ? `${h} h ${rest} min` : `${h} h`;
}

/** 12345 -> "12 345" (thousands separator without relying on toLocaleString). */
export const fmtNumber = (n: number) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, " ");

/** "in 3 days", "6 days ago", "in 2 hours", "now": quick sense of urgency next to the exact date. */
export function relative(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "";
  const diff = new Date(iso).getTime() - now;
  if (Number.isNaN(diff)) return "";
  const abs = Math.abs(diff);
  const units: [number, string][] = [
    [86_400_000, "day"],
    [3_600_000, "hour"],
    [60_000, "minute"],
  ];
  for (const [ms, unit] of units) {
    if (abs >= ms) {
      const n = Math.round(abs / ms);
      const label = `${n} ${unit}${n === 1 ? "" : "s"}`;
      return diff > 0 ? `in ${label}` : `${label} ago`;
    }
  }
  return "now";
}

export const isOverdue = (t: Pick<Task, "due_at" | "status">, now = Date.now()) =>
  !!t.due_at && new Date(t.due_at).getTime() < now && t.status !== "failed";

export const STATUS_LABEL: Record<TaskStatus, string> = {
  initializing: "Queued",
  generating: "Agent working",
  ready_for_user: "Ready",
  failed: "Failed",
};

export function hostname(url: string): string {
  const m = url.match(/^[a-z]+:\/\/([^/:?#]+)/i);
  return m ? m[1].replace(/^www\./, "") : url;
}
