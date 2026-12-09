import { useState } from "react";
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import { Tabs } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { DataTable } from "@/components/common/DataTable";
import { RemoteTable } from "@/components/common/RemoteTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { FilterBar, FilterSelect, SearchInput, toOptions } from "@/components/common/SearchFilter";
import { ExportButton } from "@/components/common/ExportButton";
import { BulkActionBar } from "@/components/common/BulkActionBar";
import { TargetPicker } from "@/components/common/TargetPicker";
import { Checkbox } from "@/components/ui/checkbox";
import { useGet, useSend } from "@/hooks/useApi";
import { useDebounce } from "@/hooks/useDebounce";
import { useAuth } from "@/hooks/useAuth";
import { SEVERITIES } from "@/lib/constants";
import { formatDate } from "@/lib/utils";

interface Overview { total_patches: number; critical_missing: number; high_missing: number; vulnerable_endpoints: number; fully_patched_endpoints: number; failed_installs: number }
interface Patch { id: number; patch_id: string; title: string; kb_article?: string; severity: string; release_date?: string; cve_ids: string[]; missing_count: number; installed_count: number; failed_count: number }
interface Vulnerable { endpoint_id: number; computer_name: string; missing_critical: number; missing_high: number; missing_total: number; compliance_score: number }

export default function PatchesPage() {
  const { data: o, isLoading } = useGet<Overview>("/patches/overview");
  const [tab, setTab] = useState("patches");
  const [search, setSearch] = useState("");
  const [severity, setSeverity] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(true);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [detail, setDetail] = useState<Patch | null>(null);
  const [deployOpen, setDeployOpen] = useState(false);
  const [groupId, setGroupId] = useState("");
  const [reboot, setReboot] = useState(false);
  const q = useDebounce(search);
  const { data: vulnerable, isLoading: vLoading } = useGet<Vulnerable[]>(tab === "vulnerable" ? "/patches/vulnerable-endpoints" : null);
  const { can } = useAuth();
  const canWrite = can("patches", "write");
  const deploy = useSend("post", "/patches/deploy", { invalidate: ["/patches"], onSuccess: () => { setDeployOpen(false); setSelected(new Set()); } });

  return (
    <div className="space-y-5">
      <PageHeader title="Security Patches" description="Missing security patches and the endpoints exposed by them." />
      <StatGrid>
        <StatCard label="Tracked patches" value={o?.total_patches ?? 0} loading={isLoading} />
        <StatCard label="Critical missing" value={o?.critical_missing ?? 0} sub="patch × endpoint" accent={o?.critical_missing ? "red" : "green"} loading={isLoading} />
        <StatCard label="High missing" value={o?.high_missing ?? 0} accent={o?.high_missing ? "amber" : "default"} loading={isLoading} />
        <StatCard label="Vulnerable endpoints" value={o?.vulnerable_endpoints ?? 0} accent={o?.vulnerable_endpoints ? "red" : "default"} loading={isLoading} />
        <StatCard label="Fully patched" value={o?.fully_patched_endpoints ?? 0} accent="green" loading={isLoading} />
        <StatCard label="Failed installs" value={o?.failed_installs ?? 0} accent={o?.failed_installs ? "red" : "default"} loading={isLoading} />
      </StatGrid>
      <Tabs tabs={[{ value: "patches", label: "Patches" }, { value: "vulnerable", label: "Vulnerable endpoints" }]} value={tab} onChange={setTab} />
      <Card>
        {tab === "patches" ? (
          <>
            <FilterBar actions={<ExportButton path="/patches/export" params={{ search: q || undefined, severity: severity || undefined, only_missing: onlyMissing || undefined }} />}>
              <SearchInput value={search} onChange={setSearch} placeholder="KB, title…" />
              <FilterSelect value={severity} onChange={setSeverity} options={toOptions(SEVERITIES)} placeholder="All severities" />
              <Checkbox label="Only patches missing somewhere" checked={onlyMissing} onChange={(e) => setOnlyMissing(e.target.checked)} />
            </FilterBar>
            {canWrite && (
              <BulkActionBar count={selected.size} onClear={() => setSelected(new Set())}>
                <Button size="sm" onClick={() => { setGroupId(""); setDeployOpen(true); }}>Deploy selected patches</Button>
              </BulkActionBar>
            )}
            <RemoteTable<Patch>
              path="/patches"
              params={{ search: q, severity, only_missing: onlyMissing }}
              selectable={canWrite}
              selected={selected}
              onSelectedChange={setSelected}
              onRowClick={setDetail}
              columns={[
                { key: "patch_id", header: "Patch", className: "font-mono text-xs" },
                { key: "title", header: "Title", className: "max-w-md" },
                { key: "severity", header: "Severity", render: (p) => <StatusBadge value={p.severity} /> },
                { key: "cve_ids", header: "CVEs", render: (p) => p.cve_ids?.length ? <Badge tone="purple">{p.cve_ids.length} CVE{p.cve_ids.length > 1 ? "s" : ""}</Badge> : "—" },
                { key: "missing_count", header: "Missing", render: (p) => <span className={p.missing_count ? "font-semibold text-red-600" : ""}>{p.missing_count}</span> },
                { key: "failed_count", header: "Failed", className: "tabular-nums" },
                { key: "installed_count", header: "Installed", className: "tabular-nums text-emerald-600" },
                { key: "release_date", header: "Released", render: (p) => <span className="text-xs">{formatDate(p.release_date, "yyyy-MM-dd")}</span> },
              ]}
            />
          </>
        ) : (
          <DataTable
            rows={vulnerable?.map((v) => ({ ...v, id: v.endpoint_id }))}
            loading={vLoading}
            columns={[
              { key: "computer_name", header: "Endpoint", render: (v) => <Link to={`/endpoints/${v.endpoint_id}?tab=updates`} className="font-medium text-primary hover:underline">{v.computer_name}</Link> },
              { key: "missing_critical", header: "Critical", render: (v) => <span className={v.missing_critical ? "font-semibold text-red-600" : ""}>{v.missing_critical}</span> },
              { key: "missing_high", header: "High", render: (v) => <span className={v.missing_high ? "font-semibold text-orange-600" : ""}>{v.missing_high}</span> },
              { key: "missing_total", header: "Total missing", className: "tabular-nums" },
              { key: "compliance_score", header: "Compliance", render: (v) => `${v.compliance_score.toFixed(0)}%` },
            ]}
          />
        )}
      </Card>
      <Dialog open={!!detail} onClose={() => setDetail(null)} title={detail?.patch_id ?? ""} description={detail?.title} size="lg">
        {detail && (
          <div className="space-y-4">
            {detail.cve_ids?.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {detail.cve_ids.map((c) => <a key={c} href={`https://nvd.nist.gov/vuln/detail/${c}`} target="_blank" rel="noreferrer"><Badge tone="purple">{c}</Badge></a>)}
              </div>
            )}
            <Card>
              <CardHeader><CardTitle>Endpoints missing this patch</CardTitle></CardHeader>
              <RemoteTable<any>
                path={`/patches/${detail.id}/endpoints`}
                params={{ status: "missing,failed,pending" }}
                pageSize={10}
                columns={[
                  { key: "computer_name", header: "Endpoint", render: (r) => <Link to={`/endpoints/${r.endpoint_id}?tab=updates`} className="text-primary hover:underline">{r.computer_name}</Link> },
                  { key: "status", header: "Status", render: (r) => <StatusBadge value={r.status} /> },
                  { key: "failure_reason", header: "Failure", className: "text-xs text-red-600" },
                ]}
              />
            </Card>
          </div>
        )}
      </Dialog>
      <Dialog
        open={deployOpen}
        onClose={() => setDeployOpen(false)}
        title={`Deploy ${selected.size} patch(es)`}
        description="Only endpoints that are actually missing a patch receive the install command."
        footer={<><Button variant="outline" onClick={() => setDeployOpen(false)}>Cancel</Button><Button loading={deploy.isPending} disabled={!groupId} onClick={() => deploy.mutate({ patch_ids: [...selected], group_id: Number(groupId), allow_reboot: reboot })}>Queue installation</Button></>}
      >
        <div className="space-y-4">
          <TargetPicker selectedCount={0} groupId={groupId} onGroupChange={setGroupId} />
          <Switch checked={reboot} onChange={setReboot} label="Allow reboot if required" />
        </div>
      </Dialog>
    </div>
  );
}
