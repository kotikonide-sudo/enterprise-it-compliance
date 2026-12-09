import { useState } from "react";
import { Link } from "react-router-dom";
import { Pie, PieChart, ResponsiveContainer, Tooltip, Cell, Legend } from "recharts";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { ChartCard, CHART, tooltipStyle } from "@/components/common/ChartCard";
import { RemoteTable } from "@/components/common/RemoteTable";
import { BoolBadge, StatusBadge } from "@/components/common/StatusBadge";
import { FilterBar, FilterSelect, SearchInput } from "@/components/common/SearchFilter";
import { ExportButton } from "@/components/common/ExportButton";
import { BulkActionBar } from "@/components/common/BulkActionBar";
import { useGet, useSend } from "@/hooks/useApi";
import { useDebounce } from "@/hooks/useDebounce";
import { useAuth } from "@/hooks/useAuth";
import { cn, timeAgo } from "@/lib/utils";

interface Overview {
  total_reporting: number; protected: number; unprotected: number; realtime_disabled: number;
  outdated_definitions: number; no_recent_scan: number; threats_detected: number; by_product: Record<string, number>;
}

const ISSUES = [
  { value: "unprotected", label: "Unprotected" }, { value: "realtime_off", label: "Real-time off" },
  { value: "outdated", label: "Outdated definitions" }, { value: "no_scan", label: "No recent scan" }, { value: "threats", label: "Threats detected" },
];

export default function AntivirusPage() {
  const { data: o, isLoading } = useGet<Overview>("/antivirus/overview");
  const [issue, setIssue] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const q = useDebounce(search);
  const { can } = useAuth();
  const canWrite = can("antivirus", "write");
  const opts = { invalidate: ["/endpoints"], onSuccess: () => setSelected(new Set()) };
  const scan = useSend("post", "/antivirus/scan", opts);
  const defs = useSend("post", "/antivirus/update-definitions", opts);
  const ids = [...selected];
  const products = Object.entries(o?.by_product ?? {}).map(([name, value]) => ({ name, value }));

  return (
    <div className="space-y-5">
      <PageHeader title="Antivirus" description="Protection status, definitions and scan history across the fleet." />
      <StatGrid>
        <StatCard label="Reporting" value={o?.total_reporting ?? 0} loading={isLoading} />
        <StatCard label="Protected" value={o?.protected ?? 0} accent="green" loading={isLoading} />
        <StatCard label="Unprotected" value={o?.unprotected ?? 0} accent={o?.unprotected ? "red" : "default"} loading={isLoading} />
        <StatCard label="Outdated defs" value={o?.outdated_definitions ?? 0} accent={o?.outdated_definitions ? "amber" : "default"} loading={isLoading} />
        <StatCard label="No recent scan" value={o?.no_recent_scan ?? 0} accent={o?.no_recent_scan ? "amber" : "default"} loading={isLoading} />
        <StatCard label="Active threats" value={o?.threats_detected ?? 0} accent={o?.threats_detected ? "red" : "green"} loading={isLoading} />
      </StatGrid>
      <div className="grid gap-4 xl:grid-cols-4">
        <ChartCard title="Products" loading={isLoading} height={240}>
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie data={products} dataKey="value" nameKey="name" innerRadius={45} outerRadius={75} paddingAngle={2}>
                {products.map((_, i) => <Cell key={i} fill={CHART.series[i % CHART.series.length]} />)}
              </Pie>
              <Tooltip {...tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>
        <Card className="xl:col-span-3">
          <FilterBar actions={<ExportButton path="/antivirus/export" params={{ issue: issue || undefined, search: q || undefined }} />}>
            <SearchInput value={search} onChange={setSearch} placeholder="Computer or product…" />
            <FilterSelect value={issue} onChange={setIssue} options={ISSUES} placeholder="All endpoints" />
          </FilterBar>
          {canWrite && (
            <BulkActionBar count={selected.size} onClear={() => setSelected(new Set())}>
              <Button size="sm" variant="outline" loading={scan.isPending} onClick={() => scan.mutate({ endpoint_ids: ids, scan_type: "quick" })}>Quick scan</Button>
              <Button size="sm" variant="outline" onClick={() => scan.mutate({ endpoint_ids: ids, scan_type: "full" })}>Full scan</Button>
              <Button size="sm" variant="outline" loading={defs.isPending} onClick={() => defs.mutate({ endpoint_ids: ids })}>Update definitions</Button>
            </BulkActionBar>
          )}
          <RemoteTable<any>
            path="/antivirus"
            params={{ issue, search: q }}
            selectable={canWrite}
            selected={selected}
            onSelectedChange={setSelected}
            selectKey={(r) => r.endpoint_id}
            columns={[
              { key: "computer_name", header: "Endpoint", render: (a) => <Link to={`/endpoints/${a.endpoint_id}?tab=security`} className="font-medium text-primary hover:underline" onClick={(e) => e.stopPropagation()}>{a.computer_name}</Link> },
              { key: "product_name", header: "Product", className: "text-xs" },
              { key: "real_time_protection", header: "Real-time", render: (a) => <BoolBadge value={a.real_time_protection} yes="On" no="Off" /> },
              { key: "service_status", header: "Service", render: (a) => <StatusBadge value={a.service_status} /> },
              { key: "definition_age_days", header: "Defs age", render: (a) => a.definition_age_days === null ? "—" : <span className={cn("tabular-nums", a.definition_age_days > 3 && "font-semibold text-amber-600")}>{a.definition_age_days}d</span> },
              { key: "last_scan_date", header: "Last scan", render: (a) => <span className="text-xs">{timeAgo(a.last_scan_date)}</span> },
              { key: "threats_detected", header: "Threats", render: (a) => <span className={cn("tabular-nums", a.threats_detected > 0 && "font-semibold text-red-600")}>{a.threats_detected}</span> },
              { key: "is_compliant", header: "Compliant", render: (a) => <BoolBadge value={a.is_compliant} /> },
            ]}
          />
        </Card>
      </div>
    </div>
  );
}
