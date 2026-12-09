import { useState } from "react";
import { Link } from "react-router-dom";
import { Download } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import { Tabs } from "@/components/ui/tabs";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { ChartCard, CHART, tooltipStyle } from "@/components/common/ChartCard";
import { DataTable } from "@/components/common/DataTable";
import { RemoteTable } from "@/components/common/RemoteTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { FilterBar, FilterSelect, SearchInput } from "@/components/common/SearchFilter";
import { ExportButton } from "@/components/common/ExportButton";
import { TargetPicker } from "@/components/common/TargetPicker";
import { MaintenanceWindows } from "@/components/updates/MaintenanceWindows";
import { useGet, useSend } from "@/hooks/useApi";
import { useDebounce } from "@/hooks/useDebounce";
import { useAuth } from "@/hooks/useAuth";
import { timeAgo, titleCase } from "@/lib/utils";
import type { UpdateItem } from "@/types";

interface Overview {
  total_endpoints: number; fully_updated: number; pending_updates: number; failed_updates: number;
  awaiting_reboot: number; by_classification: Record<string, number>; by_severity: Record<string, number>;
}
interface CatalogRow { update_id: string; kb_article?: string; title?: string; classification: string; severity: string; installed: number; pending: number; failed: number; awaiting_reboot: number }

const OUTSTANDING = "pending,failed,awaiting_reboot,downloading";

export default function UpdatesPage() {
  const { data: o, isLoading } = useGet<Overview>("/updates/overview");
  const [tab, setTab] = useState("catalog");
  const [search, setSearch] = useState("");
  const [classification, setClassification] = useState("");
  const [status, setStatus] = useState(OUTSTANDING);
  const q = useDebounce(search);
  const { data: catalog, isLoading: catLoading } = useGet<CatalogRow[]>(tab === "catalog" ? "/updates/catalog" : null, { search: q, classification, status });
  const { can } = useAuth();
  const canWrite = can("updates", "write");

  const [deployFor, setDeployFor] = useState<CatalogRow | null>(null);
  const [groupId, setGroupId] = useState("");
  const [reboot, setReboot] = useState(false);
  const [respectWindow, setRespectWindow] = useState(true);
  const deploy = useSend("post", "/updates/deploy", { invalidate: ["/updates"], onSuccess: () => setDeployFor(null) });

  const classRows = Object.entries(o?.by_classification ?? {}).map(([k, v]) => ({ name: titleCase(k), count: v }));
  const statusOptions = [{ value: OUTSTANDING, label: "Outstanding" }, { value: "failed", label: "Failed" }, { value: "awaiting_reboot", label: "Awaiting reboot" }, { value: "installed", label: "Installed" }];

  return (
    <div className="space-y-5">
      <PageHeader title="Windows Update" description="Update status reported by each endpoint's Windows Update agent." />
      <StatGrid>
        <StatCard label="Endpoints" value={o?.total_endpoints ?? 0} loading={isLoading} />
        <StatCard label="Fully updated" value={o?.fully_updated ?? 0} accent="green" loading={isLoading} />
        <StatCard label="Pending installs" value={o?.pending_updates ?? 0} accent={o?.pending_updates ? "amber" : "default"} loading={isLoading} />
        <StatCard label="Failed installs" value={o?.failed_updates ?? 0} accent={o?.failed_updates ? "red" : "default"} loading={isLoading} />
        <StatCard label="Awaiting reboot" value={o?.awaiting_reboot ?? 0} sub="endpoints" accent={o?.awaiting_reboot ? "amber" : "default"} loading={isLoading} />
        <StatCard label="Critical outstanding" value={o?.by_severity?.critical ?? 0} accent={o?.by_severity?.critical ? "red" : "default"} loading={isLoading} />
      </StatGrid>
      <ChartCard title="Outstanding updates by classification" loading={isLoading} height={200}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={classRows} margin={{ left: -20, right: 8, top: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
            <XAxis dataKey="name" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <Tooltip {...tooltipStyle} />
            <Bar dataKey="count" fill={CHART.primary} radius={[4, 4, 0, 0]} barSize={36} />
          </BarChart>
        </ResponsiveContainer>
      </ChartCard>
      <Tabs tabs={[{ value: "catalog", label: "By update" }, { value: "endpoints", label: "By endpoint" }, { value: "windows", label: "Maintenance windows" }]} value={tab} onChange={setTab} />
      {tab === "windows" ? <MaintenanceWindows canWrite={canWrite} /> : (
        <Card>
          <FilterBar actions={<ExportButton path="/updates/export" params={{ search: q || undefined, classification: classification || undefined, status: status || undefined }} />}>
            <SearchInput value={search} onChange={setSearch} placeholder="Title or KB…" />
            <FilterSelect value={classification} onChange={setClassification} placeholder="All classifications"
              options={["security", "critical", "feature", "driver", "definition", "other"].map((c) => ({ value: c, label: titleCase(c) }))} />
            <FilterSelect value={status} onChange={setStatus} placeholder="Any status" options={statusOptions} />
          </FilterBar>
          {tab === "catalog" ? (
            <DataTable
              rows={catalog?.map((c, i) => ({ ...c, id: i }))}
              loading={catLoading}
              columns={[
                { key: "kb_article", header: "KB", className: "font-mono text-xs" },
                { key: "title", header: "Title", className: "max-w-md" },
                { key: "classification", header: "Class", render: (c) => titleCase(c.classification) },
                { key: "severity", header: "Severity", render: (c) => <StatusBadge value={c.severity} /> },
                { key: "installed", header: "Installed", className: "tabular-nums text-emerald-600" },
                { key: "pending", header: "Pending", className: "tabular-nums" },
                { key: "failed", header: "Failed", render: (c) => <span className={c.failed ? "font-semibold text-red-600" : ""}>{c.failed}</span> },
                { key: "awaiting_reboot", header: "Reboot", className: "tabular-nums" },
                {
                  key: "x", header: "",
                  render: (c) => canWrite && (c.pending + c.failed > 0) && (
                    <Button size="sm" variant="outline" onClick={() => { setDeployFor(c); setGroupId(""); }}><Download className="h-4 w-4" /> Deploy</Button>
                  ),
                },
              ]}
            />
          ) : (
            <RemoteTable<UpdateItem>
              path="/updates"
              params={{ search: q, classification, status }}
              columns={[
                { key: "computer_name", header: "Endpoint", render: (u) => <Link to={`/endpoints/${u.endpoint_id}?tab=updates`} className="font-medium text-primary hover:underline">{u.computer_name}</Link> },
                { key: "kb_article", header: "KB", className: "font-mono text-xs" },
                { key: "title", header: "Title", className: "max-w-md text-xs" },
                { key: "severity", header: "Severity", render: (u) => <StatusBadge value={u.severity} /> },
                { key: "status", header: "Status", render: (u) => <StatusBadge value={u.status} /> },
                { key: "failure_reason", header: "Failure", className: "max-w-xs truncate text-xs text-red-600" },
                { key: "detected_at", header: "Detected", render: (u) => <span className="text-xs">{timeAgo(u.detected_at)}</span> },
              ]}
            />
          )}
        </Card>
      )}
      <Dialog
        open={!!deployFor}
        onClose={() => setDeployFor(null)}
        title={`Deploy ${deployFor?.kb_article ?? deployFor?.update_id}`}
        description={deployFor?.title}
        footer={
          <>
            <Button variant="outline" onClick={() => setDeployFor(null)}>Cancel</Button>
            <Button loading={deploy.isPending} disabled={!groupId}
              onClick={() => deploy.mutate({ update_ids: [deployFor!.update_id], group_id: Number(groupId), allow_reboot: reboot, respect_maintenance_window: respectWindow })}>
              Queue installation
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <TargetPicker selectedCount={0} groupId={groupId} onGroupChange={setGroupId} />
          <Switch checked={respectWindow} onChange={setRespectWindow} label="Wait for the endpoint's maintenance window" />
          <Switch checked={reboot} onChange={setReboot} label="Allow reboot if required" />
          <p className="text-xs text-muted-foreground">To target individual machines, use the Actions menu on the Endpoints page.</p>
        </div>
      </Dialog>
    </div>
  );
}
