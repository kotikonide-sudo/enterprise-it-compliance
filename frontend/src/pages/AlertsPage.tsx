import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Tabs } from "@/components/ui/tabs";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { DataTable } from "@/components/common/DataTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { FilterBar, FilterSelect, SearchInput, toOptions } from "@/components/common/SearchFilter";
import { ExportButton } from "@/components/common/ExportButton";
import { BulkActionBar } from "@/components/common/BulkActionBar";
import { AlertDetail } from "@/components/alerts/AlertDetail";
import { IncidentForm } from "@/components/alerts/IncidentForm";
import { EscalationRules } from "@/components/alerts/EscalationRules";
import { useAlertOverview, useAlerts } from "@/hooks/useAlerts";
import { useListParams } from "@/hooks/useListParams";
import { useSend } from "@/hooks/useApi";
import { useAuth } from "@/hooks/useAuth";
import { ALERT_STATUSES, SEVERITIES } from "@/lib/constants";
import { timeAgo, titleCase } from "@/lib/utils";

const FILTERS = ["status", "severity", "alert_type", "id", "tab"];

export default function AlertsPage() {
  const list = useListParams(FILTERS);
  const tab = list.filters.tab || "alerts";
  const { id: openId, tab: _t, ...params } = list.apiParams as Record<string, unknown>;
  const statusFilter = list.filters.status;
  const { data, isLoading } = useAlerts({ ...params, active_only: statusFilter ? undefined : true });
  const { data: o, isLoading: oLoading } = useAlertOverview();
  const { can } = useAuth();
  const canWrite = can("alerts", "write");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [incidentOpen, setIncidentOpen] = useState(false);
  const bulk = useSend("post", "/alerts/bulk", { invalidate: ["/alerts", "/compliance"], onSuccess: () => setSelected(new Set()) });
  const run = (action: string) => bulk.mutate({ ids: [...selected], action, resolution_notes: action === "resolve" ? "Bulk resolved" : undefined });
  const types = Object.keys(o?.by_type ?? {});

  return (
    <div className="space-y-5">
      <PageHeader
        title="Alerts & Incidents"
        description="Raised automatically from agent telemetry and policy results; telemetry alerts close themselves when the condition clears."
        actions={canWrite && <Button size="sm" onClick={() => setIncidentOpen(true)}><Plus className="h-4 w-4" /> New incident</Button>}
      />
      <StatGrid>
        <StatCard label="Open" value={o?.open ?? 0} accent={o?.open ? "red" : "green"} loading={oLoading} />
        <StatCard label="Acknowledged" value={o?.acknowledged ?? 0} loading={oLoading} />
        <StatCard label="Investigating" value={o?.investigating ?? 0} loading={oLoading} />
        <StatCard label="Critical active" value={o?.by_severity?.critical ?? 0} accent={o?.by_severity?.critical ? "red" : "default"} loading={oLoading} />
        <StatCard label="High active" value={o?.by_severity?.high ?? 0} accent={o?.by_severity?.high ? "amber" : "default"} loading={oLoading} />
        <StatCard label="Resolved (7d)" value={o?.resolved_7d ?? 0} accent="green" loading={oLoading} />
      </StatGrid>
      <Tabs tabs={[{ value: "alerts", label: "Alerts" }, { value: "escalation", label: "Escalation rules" }]} value={tab} onChange={(v) => list.set("tab", v === "alerts" ? "" : v)} />
      {tab === "escalation" ? <EscalationRules canWrite={canWrite} /> : (
        <Card>
          <FilterBar actions={<ExportButton path="/alerts/export" params={{ ...params, active_only: statusFilter ? undefined : true }} />}>
            <SearchInput value={list.search} onChange={list.setSearch} />
            <FilterSelect value={statusFilter} onChange={(v) => list.setFilter("status", v)} options={toOptions(ALERT_STATUSES)} placeholder="Active (open/ack/investigating)" />
            <FilterSelect value={list.filters.severity} onChange={(v) => list.setFilter("severity", v)} options={toOptions(SEVERITIES)} placeholder="All severities" />
            <FilterSelect value={list.filters.alert_type} onChange={(v) => list.setFilter("alert_type", v)} options={toOptions(types)} placeholder="All types" />
          </FilterBar>
          {canWrite && (
            <BulkActionBar count={selected.size} onClear={() => setSelected(new Set())}>
              <Button size="sm" variant="outline" loading={bulk.isPending} onClick={() => run("acknowledge")}>Acknowledge</Button>
              <Button size="sm" variant="outline" onClick={() => run("resolve")}>Resolve</Button>
              <Button size="sm" variant="outline" onClick={() => run("mute")}>Mute</Button>
              <Button size="sm" variant="outline" onClick={() => run("close")}>Close</Button>
            </BulkActionBar>
          )}
          <DataTable
            rows={data?.items}
            loading={isLoading}
            page={data?.page}
            pages={data?.pages}
            total={data?.total}
            onPageChange={list.setPage}
            onRowClick={(a) => list.set("id", String(a.id))}
            selectable={canWrite}
            selected={selected}
            onSelectedChange={setSelected}
            columns={[
              { key: "severity", header: "Severity", render: (a) => <StatusBadge value={a.severity} /> },
              { key: "title", header: "Alert", render: (a) => <div className={a.is_muted ? "opacity-60" : ""}><p className="font-medium">{a.title}</p><p className="text-xs text-muted-foreground">{titleCase(a.alert_type)}{a.is_muted && " · muted"}</p></div> },
              { key: "computer_name", header: "Endpoint", render: (a) => a.endpoint_id ? <Link to={`/endpoints/${a.endpoint_id}`} className="text-primary hover:underline" onClick={(e) => e.stopPropagation()}>{a.computer_name}</Link> : "—" },
              { key: "status", header: "Status", render: (a) => <StatusBadge value={a.status} /> },
              { key: "assignee_name", header: "Assignee", className: "text-xs" },
              { key: "created_at", header: "Raised", render: (a) => <span className="text-xs">{timeAgo(a.created_at)}</span> },
            ]}
          />
        </Card>
      )}
      <AlertDetail id={openId ? Number(openId) : null} onClose={() => list.set("id", "")} canWrite={canWrite} />
      <IncidentForm open={incidentOpen} onClose={() => setIncidentOpen(false)} />
    </div>
  );
}
