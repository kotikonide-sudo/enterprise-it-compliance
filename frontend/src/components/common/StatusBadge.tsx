import { Badge, type BadgeTone } from "@/components/ui/badge";
import { titleCase } from "@/lib/utils";

const TONES: Record<string, BadgeTone> = {
  // endpoint
  online: "green", offline: "gray", maintenance: "amber", decommissioned: "gray",
  // severity
  critical: "red", high: "orange", medium: "amber", low: "blue", important: "orange", moderate: "amber",
  // alert status
  open: "red", acknowledged: "amber", investigating: "purple", resolved: "green", closed: "gray",
  // policy deployment
  draft: "gray", testing: "blue", pilot: "purple", deployed: "green", retired: "gray",
  // enforcement
  monitor: "blue", enforce: "red", audit: "gray",
  // update/patch/command
  installed: "green", pending: "amber", failed: "red", missing: "red", awaiting_reboot: "purple",
  downloading: "blue", not_applicable: "gray", delivered: "blue", completed: "green", cancelled: "gray", expired: "gray",
  // usb
  connected: "blue", disconnected: "gray", blocked: "red", allowed: "green",
  // bitlocker
  encrypted: "green", encrypting: "blue", decrypted: "red", suspended: "amber", unknown: "gray",
  // integrations / exceptions / misc
  not_configured: "gray", error: "red", approved: "green", rejected: "red",
  success: "green", failure: "red", running: "green", stopped: "red", disabled: "red",
  allow: "green", block: "red",
};

export function StatusBadge({ value, label }: { value?: string | null; label?: string }) {
  if (!value) return <span className="text-muted-foreground">—</span>;
  return <Badge tone={TONES[value] ?? "default"}>{label ?? titleCase(value)}</Badge>;
}

export function BoolBadge({ value, yes = "Yes", no = "No", invert }: { value?: boolean | null; yes?: string; no?: string; invert?: boolean }) {
  if (value === null || value === undefined) return <span className="text-muted-foreground">—</span>;
  const good = invert ? !value : value;
  return <Badge tone={good ? "green" : "red"}>{value ? yes : no}</Badge>;
}
