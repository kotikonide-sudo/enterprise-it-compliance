import { useState } from "react";
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { RemoteTable } from "@/components/common/RemoteTable";
import { BoolBadge } from "@/components/common/StatusBadge";
import { FilterBar, FilterSelect, SearchInput } from "@/components/common/SearchFilter";
import { ExportButton } from "@/components/common/ExportButton";
import { BulkActionBar } from "@/components/common/BulkActionBar";
import { useGet, useSend } from "@/hooks/useApi";
import { useDebounce } from "@/hooks/useDebounce";
import { useAuth } from "@/hooks/useAuth";
import { timeAgo } from "@/lib/utils";

interface Overview {
  total_reporting: number; fully_enabled: number; partially_enabled: number; disabled: number;
  compliant: number; non_compliant: number; profile_disabled_counts: Record<string, number>;
}

export default function FirewallPage() {
  const { data: o, isLoading } = useGet<Overview>("/firewall/overview");
  const [state, setState] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const q = useDebounce(search);
  const { can } = useAuth();
  const canWrite = can("firewall", "write");
  const enable = useSend("post", "/firewall/enable", { onSuccess: () => setSelected(new Set()) });
  const total = o?.total_reporting || 1;

  return (
    <div className="space-y-5">
      <PageHeader title="Firewall" description="Windows Defender Firewall profile status per endpoint." />
      <StatGrid>
        <StatCard label="Reporting" value={o?.total_reporting ?? 0} loading={isLoading} />
        <StatCard label="All profiles on" value={o?.fully_enabled ?? 0} accent="green" loading={isLoading} />
        <StatCard label="Partially on" value={o?.partially_enabled ?? 0} accent={o?.partially_enabled ? "amber" : "default"} loading={isLoading} />
        <StatCard label="Disabled" value={o?.disabled ?? 0} accent={o?.disabled ? "red" : "default"} loading={isLoading} />
        <StatCard label="Compliant" value={o?.compliant ?? 0} accent="green" loading={isLoading} />
        <StatCard label="Non-compliant" value={o?.non_compliant ?? 0} accent={o?.non_compliant ? "red" : "default"} loading={isLoading} />
      </StatGrid>
      <div className="grid gap-4 xl:grid-cols-4">
        <Card>
          <CardHeader><CardTitle>Profiles enabled</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            {(["domain", "private", "public"] as const).map((p) => {
              const off = o?.profile_disabled_counts?.[p] ?? 0;
              const pct = ((total - off) / total) * 100;
              return (
                <div key={p}>
                  <div className="mb-1 flex justify-between text-sm"><span className="capitalize">{p}</span><span className="tabular-nums text-muted-foreground">{off} off</span></div>
                  <Progress value={pct} barClassName={pct === 100 ? "bg-emerald-500" : pct >= 90 ? "bg-amber-500" : "bg-red-500"} />
                </div>
              );
            })}
          </CardContent>
        </Card>
        <Card className="xl:col-span-3">
          <FilterBar actions={<ExportButton path="/firewall/export" params={{ state: state || undefined, search: q || undefined }} />}>
            <SearchInput value={search} onChange={setSearch} placeholder="Computer…" />
            <FilterSelect value={state} onChange={setState} placeholder="All states"
              options={[{ value: "enabled", label: "All profiles on" }, { value: "partial", label: "Partially on" }, { value: "disabled", label: "Disabled" }]} />
          </FilterBar>
          {canWrite && (
            <BulkActionBar count={selected.size} onClear={() => setSelected(new Set())}>
              <Button size="sm" variant="outline" loading={enable.isPending} onClick={() => enable.mutate({ endpoint_ids: [...selected] })}>Enable all profiles</Button>
            </BulkActionBar>
          )}
          <RemoteTable<any>
            path="/firewall"
            params={{ state, search: q }}
            selectable={canWrite}
            selected={selected}
            onSelectedChange={setSelected}
            selectKey={(r) => r.endpoint_id}
            columns={[
              { key: "computer_name", header: "Endpoint", render: (f) => <Link to={`/endpoints/${f.endpoint_id}?tab=security`} className="font-medium text-primary hover:underline">{f.computer_name}</Link> },
              { key: "domain", header: "Domain", render: (f) => <BoolBadge value={f.domain_profile_enabled} yes="On" no="Off" /> },
              { key: "private", header: "Private", render: (f) => <BoolBadge value={f.private_profile_enabled} yes="On" no="Off" /> },
              { key: "public", header: "Public", render: (f) => <BoolBadge value={f.public_profile_enabled} yes="On" no="Off" /> },
              { key: "public_inbound_action", header: "Public inbound", className: "text-xs" },
              { key: "is_compliant", header: "Compliant", render: (f) => <BoolBadge value={f.is_compliant} /> },
              { key: "checked_at", header: "Checked", render: (f) => <span className="text-xs">{timeAgo(f.checked_at)}</span> },
            ]}
          />
        </Card>
      </div>
    </div>
  );
}
