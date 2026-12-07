import { Monitor, Wifi, WifiOff, CheckCircle2, XCircle, Gauge } from "lucide-react";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import type { DashboardSummary } from "@/types";

export function EndpointStats({ data, loading }: { data?: DashboardSummary; loading: boolean }) {
  const e = data?.endpoints;
  const pct = e && e.total ? Math.round((e.compliant / e.total) * 100) : 0;
  return (
    <StatGrid>
      <StatCard label="Endpoints" value={e?.total ?? 0} icon={<Monitor className="h-4 w-4" />} to="/endpoints" loading={loading} />
      <StatCard label="Online" value={e?.online ?? 0} accent="green" icon={<Wifi className="h-4 w-4" />} to="/endpoints?status=online" loading={loading} />
      <StatCard label="Offline" value={e?.offline ?? 0} accent={e?.offline ? "amber" : "default"} icon={<WifiOff className="h-4 w-4" />} to="/endpoints?status=offline" loading={loading} />
      <StatCard label="Compliant" value={e?.compliant ?? 0} sub={`${pct}% of fleet`} accent="green" icon={<CheckCircle2 className="h-4 w-4" />} to="/endpoints?compliance=compliant" loading={loading} />
      <StatCard label="Non-compliant" value={e?.non_compliant ?? 0} accent={e?.non_compliant ? "red" : "default"} icon={<XCircle className="h-4 w-4" />} to="/endpoints?compliance=non_compliant" loading={loading} />
      <StatCard
        label="Avg. score"
        value={`${(data?.average_compliance ?? 0).toFixed(1)}%`}
        sub={`Threshold ${data?.compliance_threshold ?? 80}%`}
        accent={(data?.average_compliance ?? 0) >= (data?.compliance_threshold ?? 80) ? "green" : "amber"}
        icon={<Gauge className="h-4 w-4" />}
        loading={loading}
      />
    </StatGrid>
  );
}
