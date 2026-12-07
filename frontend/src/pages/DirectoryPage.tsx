import { useState } from "react";
import { Link } from "react-router-dom";
import { FolderTree, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Tabs } from "@/components/ui/tabs";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { DataTable } from "@/components/common/DataTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ComplianceScore } from "@/components/common/ComplianceScore";
import { FilterBar, SearchInput } from "@/components/common/SearchFilter";
import { EmptyState } from "@/components/common/EmptyState";
import { ExportButton } from "@/components/common/ExportButton";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { useGet, useSend } from "@/hooks/useApi";
import { useDebounce } from "@/hooks/useDebounce";
import { useAuth } from "@/hooks/useAuth";
import { formatDate, timeAgo } from "@/lib/utils";

interface Source { id: number; name: string; is_enabled: boolean; status: string; last_sync?: string; error_message?: string }
interface Summary {
  total: number; managed: number; missing_agent: number; stale: number; disabled: number;
  agents_not_in_directory: number; coverage_percent: number | null; stale_days: number; sources: Source[];
}
interface Computer {
  id: number; name: string; dns_hostname?: string; ou?: string; distinguished_name?: string; operating_system?: string;
  os_version?: string; enabled: boolean; last_logon?: string; when_created?: string; description?: string;
  coverage: string; endpoint_id?: number; endpoint_status?: string; compliance_score?: number | null; last_checkin?: string;
}
interface Page<T> { items: T[]; total: number; page: number; pages: number }
interface Orphan { id: number; computer_name: string; domain_name?: string; status?: string; last_checkin?: string; operating_system?: string }

const COVERAGE: Record<string, { label: string; tone: "green" | "red" | "amber" | "gray" }> = {
  managed: { label: "Agent installed", tone: "green" },
  missing_agent: { label: "No agent", tone: "red" },
  stale: { label: "Stale", tone: "amber" },
  disabled: { label: "Disabled in AD", tone: "gray" },
};

export default function DirectoryPage() {
  const { data: s, isLoading } = useGet<Summary>("/directory/summary");
  const { can } = useAuth();
  const canSync = can("integrations", "write");
  const [tab, setTab] = useState("computers");
  const [coverage, setCoverage] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<{ by: string; dir: "asc" | "desc" }>({ by: "name", dir: "asc" });
  const q = useDebounce(search);
  const { data: computers, isLoading: cLoading } = useGet<Page<Computer>>(tab === "computers" ? "/directory/computers" : null,
    { search: q, coverage, page, page_size: 50, sort_by: sort.by, sort_dir: sort.dir });
  const { data: orphans, isLoading: oLoading } = useGet<Orphan[]>(tab === "orphans" ? "/directory/agents-not-in-directory" : null);
  const [result, setResult] = useState<{ success: boolean; message: string } | null>(null);
  const sync = useSend<{ id: number }, { success: boolean; message: string }>("post", (v) => `/integrations/${v.id}/sync`,
    { invalidate: ["/directory", "/integrations"], onSuccess: setResult });

  if (isLoading) return <LoadingSpinner />;
  const sources = s?.sources ?? [];
  const pick = (c: string) => { setTab("computers"); setCoverage(c); setPage(1); };

  if (!sources.length) {
    return (
      <div className="space-y-4">
        <PageHeader title="AD Computers" description="Computer accounts from Active Directory, matched against reporting agents." />
        <Card>
          <EmptyState icon={<FolderTree className="h-8 w-8" />} title="Active Directory isn't connected"
            description="Add an Active Directory integration with a read-only service account to pull computer accounts and see which machines have no agent."
            action={can("integrations") && <Link to="/integrations"><Button size="sm">Go to Integrations</Button></Link>} />
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <PageHeader title="AD Computers"
        description={`Computer accounts from Active Directory, matched to agents by name. Stale means no AD logon for ${s?.stale_days} days.`}
        actions={canSync && sources.map((src) => (
          <Button key={src.id} size="sm" variant="outline" loading={sync.isPending && sync.variables?.id === src.id}
            onClick={() => sync.mutate({ id: src.id })}>
            <RefreshCw className="h-4 w-4" /> Sync {sources.length > 1 ? src.name : "now"}
          </Button>
        ))} />

      {sources.map((src) => (
        <p key={src.id} className="-mt-3 text-xs text-muted-foreground">
          {src.name}: last synced {timeAgo(src.last_sync)}{src.is_enabled ? "" : " (automatic sync off: integration disabled)"}
        </p>
      ))}
      {result && <Alert tone={result.success ? "info" : "error"}>{result.message}</Alert>}
      {!result && sources.filter((src) => src.status === "error").map((src) => (
        <Alert key={src.id} tone="error">{src.name}: {src.error_message}</Alert>
      ))}

      <StatGrid>
        <StatCard label="Agent coverage" value={s?.coverage_percent == null ? "—" : `${s.coverage_percent}%`}
          accent={s?.coverage_percent == null ? "default" : s.coverage_percent >= 95 ? "green" : s.coverage_percent >= 80 ? "amber" : "red"}
          sub="of active AD computers" />
        <StatCard label="Agent installed" value={s?.managed ?? 0} accent="green" sub={<button className="hover:underline" onClick={() => pick("managed")}>Show</button>} />
        <StatCard label="No agent" value={s?.missing_agent ?? 0} accent={s?.missing_agent ? "red" : "green"} sub={<button className="hover:underline" onClick={() => pick("missing_agent")}>Show</button>} />
        <StatCard label="Stale or never used" value={s?.stale ?? 0} accent={s?.stale ? "amber" : "default"} sub={<button className="hover:underline" onClick={() => pick("stale")}>Show</button>} />
        <StatCard label="Disabled in AD" value={s?.disabled ?? 0} sub={<button className="hover:underline" onClick={() => pick("disabled")}>Show</button>} />
        <StatCard label="Agents not in AD" value={s?.agents_not_in_directory ?? 0} accent={s?.agents_not_in_directory ? "amber" : "default"}
          sub={<button className="hover:underline" onClick={() => setTab("orphans")}>Show</button>} />
      </StatGrid>

      <Tabs tabs={[{ value: "computers", label: `AD computers (${s?.total ?? 0})` }, { value: "orphans", label: `Agents not in AD (${s?.agents_not_in_directory ?? 0})` }]}
        value={tab} onChange={setTab} />
      <Card>
        {tab === "computers" ? (
          <>
            <FilterBar>
              <SearchInput value={search} onChange={(v) => { setSearch(v); setPage(1); }} placeholder="Name, OU or description…" />
              <Select className="sm:w-48" value={coverage} placeholder="All computers" onChange={(e) => { setCoverage(e.target.value); setPage(1); }}
                options={Object.entries(COVERAGE).map(([value, c]) => ({ value, label: c.label }))} />
              <ExportButton path="/directory/computers/export" params={{ search: q || undefined, coverage: coverage || undefined }} />
            </FilterBar>
            <DataTable
              rows={computers?.items}
              loading={cLoading}
              page={computers?.page}
              pages={computers?.pages}
              total={computers?.total}
              onPageChange={setPage}
              sortBy={sort.by}
              sortDir={sort.dir}
              onSort={(by, dir) => setSort({ by, dir })}
              empty={<EmptyState title="No computers" description={s?.total ? "Nothing matches these filters." : "Run a sync to pull computer accounts."} />}
              columns={[
                {
                  key: "name", header: "Name", sortable: true,
                  render: (c) => (
                    <div>
                      {c.endpoint_id ? <Link to={`/endpoints/${c.endpoint_id}`} className="font-medium text-primary hover:underline">{c.name}</Link> : <span className="font-medium">{c.name}</span>}
                      {c.description && <p className="max-w-[16rem] truncate text-xs text-muted-foreground" title={c.description}>{c.description}</p>}
                    </div>
                  ),
                },
                { key: "ou", header: "OU", sortable: true, render: (c) => <span className="text-xs" title={c.distinguished_name}>{c.ou ?? "—"}</span> },
                { key: "operating_system", header: "Operating system", sortable: true, render: (c) => <span className="text-xs">{c.operating_system ?? "—"}</span> },
                { key: "last_logon", header: "Last AD logon", sortable: true, render: (c) => <span className="text-xs" title={formatDate(c.last_logon)}>{c.last_logon ? timeAgo(c.last_logon) : "never"}</span> },
                { key: "coverage", header: "Agent", render: (c) => <Badge tone={COVERAGE[c.coverage]?.tone ?? "gray"}>{COVERAGE[c.coverage]?.label ?? c.coverage}</Badge> },
                { key: "endpoint_status", header: "Status", render: (c) => c.endpoint_id ? <StatusBadge value={c.endpoint_status} /> : "—" },
                { key: "compliance_score", header: "Compliance", render: (c) => c.endpoint_id ? <ComplianceScore score={c.compliance_score} /> : "—" },
              ]}
            />
          </>
        ) : (
          <>
            <FilterBar><span className="text-sm text-muted-foreground">Endpoints reporting through an agent with no matching computer account in the synced part of AD: workgroup machines, other domains, or renamed computers.</span></FilterBar>
            <DataTable
              rows={orphans}
              loading={oLoading}
              empty={<EmptyState title="Every agent matches an AD computer" />}
              columns={[
                { key: "computer_name", header: "Name", render: (e) => <Link to={`/endpoints/${e.id}`} className="font-medium text-primary hover:underline">{e.computer_name}</Link> },
                { key: "domain_name", header: "Domain", className: "text-xs" },
                { key: "operating_system", header: "Operating system", className: "text-xs" },
                { key: "status", header: "Status", render: (e) => <StatusBadge value={e.status} /> },
                { key: "last_checkin", header: "Last check-in", render: (e) => <span className="text-xs">{timeAgo(e.last_checkin)}</span> },
              ]}
            />
          </>
        )}
      </Card>
    </div>
  );
}
