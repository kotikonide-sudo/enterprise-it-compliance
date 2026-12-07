import { ShieldAlert, Flame, Lock, Bug, RotateCcw, Usb } from "lucide-react";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import type { DashboardSummary } from "@/types";

export function SecurityStats({ data, loading }: { data?: DashboardSummary; loading: boolean }) {
  const s = data?.security ?? {};
  const warn = (n?: number) => (n ? "red" : "green") as "red" | "green";
  return (
    <StatGrid>
      <StatCard label="AV issues" value={s.antivirus_issues ?? 0} sub={`${s.threats_detected ?? 0} active threats`} accent={warn(s.antivirus_issues)} icon={<ShieldAlert className="h-4 w-4" />} to="/antivirus" loading={loading} />
      <StatCard label="Firewall issues" value={s.firewall_issues ?? 0} accent={warn(s.firewall_issues)} icon={<Flame className="h-4 w-4" />} to="/firewall" loading={loading} />
      <StatCard label="Not encrypted" value={s.bitlocker_issues ?? 0} accent={warn(s.bitlocker_issues)} icon={<Lock className="h-4 w-4" />} to="/security" loading={loading} />
      <StatCard label="Missing critical patches" value={s.missing_critical_patches ?? 0} sub="endpoints affected" accent={warn(s.missing_critical_patches)} icon={<Bug className="h-4 w-4" />} to="/patches" loading={loading} />
      <StatCard label="Pending reboot" value={s.pending_reboot ?? 0} accent={s.pending_reboot ? "amber" : "green"} icon={<RotateCcw className="h-4 w-4" />} to="/updates" loading={loading} />
      <StatCard label="USB blocked (24h)" value={s.usb_blocked_24h ?? 0} accent={s.usb_blocked_24h ? "amber" : "default"} icon={<Usb className="h-4 w-4" />} to="/usb" loading={loading} />
    </StatGrid>
  );
}
