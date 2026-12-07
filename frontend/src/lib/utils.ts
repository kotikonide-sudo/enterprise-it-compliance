import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { formatDistanceToNowStrict, format } from "date-fns";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

// API timestamps are naive UTC; append Z so the browser converts to local time
export function parseDate(value?: string | null): Date | null {
  if (!value) return null;
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(value) ? value : `${value}Z`);
}

export function formatDate(value?: string | null, pattern = "yyyy-MM-dd HH:mm"): string {
  const d = parseDate(value);
  return d ? format(d, pattern) : "—";
}

export function timeAgo(value?: string | null): string {
  const d = parseDate(value);
  return d ? `${formatDistanceToNowStrict(d)} ago` : "never";
}

export function formatBytes(bytes?: number | null): string {
  if (!bytes) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let i = 0;
  let n = bytes;
  while (n >= 1024 && i < units.length - 1) {
    n /= 1024;
    i++;
  }
  return `${n.toFixed(n < 10 && i > 0 ? 1 : 0)} ${units[i]}`;
}

export function titleCase(value?: string | null): string {
  if (!value) return "—";
  return value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function scoreColor(score: number, threshold = 80): string {
  if (score >= threshold) return "text-emerald-600 dark:text-emerald-400";
  if (score >= threshold - 20) return "text-amber-600 dark:text-amber-400";
  return "text-red-600 dark:text-red-400";
}

export function scoreBg(score: number, threshold = 80): string {
  if (score >= threshold) return "bg-emerald-500";
  if (score >= threshold - 20) return "bg-amber-500";
  return "bg-red-500";
}

export function toNumber(v: unknown): number {
  const n = typeof v === "string" ? parseFloat(v) : (v as number);
  return Number.isFinite(n) ? n : 0;
}
