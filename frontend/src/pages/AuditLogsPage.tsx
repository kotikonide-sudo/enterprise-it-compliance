import { useState } from "react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { DataTable } from "@/components/common/DataTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DetailList } from "@/components/common/DetailList";
import { ExportButton } from "@/components/common/ExportButton";
import { FilterBar, FilterSelect, SearchInput } from "@/components/common/SearchFilter";
import { useGet } from "@/hooks/useApi";
import { useListParams } from "@/hooks/useListParams";
import { formatDate } from "@/lib/utils";
import type { AuditLog, Paginated } from "@/types";

const FILTERS = ["action", "result", "resource_type", "start", "end"];

function Json({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span className="text-muted-foreground">—</span>;
  return <pre className="max-h-64 overflow-auto rounded-md bg-muted/60 p-2 text-xs">{JSON.stringify(value, null, 2)}</pre>;
}

export default function AuditLogsPage() {
  const list = useListParams(FILTERS);
  const { start, end, ...rest } = list.apiParams as Record<string, any>;
  const params = { ...rest, start: start ? `${start}T00:00:00` : undefined, end: end ? `${end}T23:59:59` : undefined };
  const { data, isLoading } = useGet<Paginated<AuditLog>>("/audit", params);
  const { data: actions } = useGet<string[]>("/audit/actions", undefined, { staleTime: 60_000 });
  const [detail, setDetail] = useState<AuditLog | null>(null);
  const prefixes = [...new Set((actions ?? []).map((a) => a.split(".")[0]))];

  return (
    <div className="space-y-4">
      <PageHeader title="Audit Logs" description="Every change made in the console, every sign-in, and every denied request." />
      <Card>
        <FilterBar actions={<ExportButton path="/audit/export" params={{ action: list.filters.action, result: list.filters.result, start: params.start, end: params.end }} />}>
          <SearchInput value={list.search} onChange={list.setSearch} placeholder="User, action, details…" />
          <FilterSelect value={list.filters.action} onChange={(v) => list.setFilter("action", v)} options={prefixes.map((p) => ({ value: p, label: p }))} placeholder="All actions" />
          <FilterSelect value={list.filters.result} onChange={(v) => list.setFilter("result", v)} options={["success", "failure", "error"].map((r) => ({ value: r, label: r }))} placeholder="Any result" />
          <Input type="date" className="w-full sm:w-40" value={list.filters.start} onChange={(e) => list.setFilter("start", e.target.value)} aria-label="From date" />
          <Input type="date" className="w-full sm:w-40" value={list.filters.end} onChange={(e) => list.setFilter("end", e.target.value)} aria-label="To date" />
        </FilterBar>
        <DataTable
          rows={data?.items}
          loading={isLoading}
          page={data?.page}
          pages={data?.pages}
          total={data?.total}
          onPageChange={list.setPage}
          onRowClick={setDetail}
          columns={[
            { key: "timestamp", header: "Time", render: (l) => <span className="whitespace-nowrap text-xs">{formatDate(l.timestamp, "yyyy-MM-dd HH:mm:ss")}</span> },
            { key: "username", header: "User", className: "text-xs" },
            { key: "action", header: "Action", className: "font-mono text-xs" },
            { key: "resource", header: "Resource", render: (l) => l.resource_type ? <span className="text-xs">{l.resource_type}{l.resource_id && ` #${l.resource_id}`}</span> : "—" },
            { key: "result", header: "Result", render: (l) => <StatusBadge value={l.result} /> },
            { key: "source_ip", header: "IP", className: "font-mono text-xs" },
            { key: "details", header: "Details", className: "max-w-xs truncate text-xs text-muted-foreground" },
          ]}
        />
      </Card>
      <Dialog open={!!detail} onClose={() => setDetail(null)} size="lg" title={detail?.action ?? ""} description={detail ? formatDate(detail.timestamp, "yyyy-MM-dd HH:mm:ss") : undefined}>
        {detail && (
          <div className="space-y-4">
            <DetailList items={[
              ["User", detail.username], ["Result", <StatusBadge value={detail.result} />],
              ["Resource", detail.resource_type && `${detail.resource_type} #${detail.resource_id ?? ""}`], ["Source IP", detail.source_ip],
              ["User agent", <span className="text-xs">{detail.user_agent}</span>], ["Details", detail.details],
            ]} />
            <div className="grid gap-3 md:grid-cols-2">
              <div><p className="mb-1 text-xs font-medium text-muted-foreground">Before</p><Json value={detail.previous_value} /></div>
              <div><p className="mb-1 text-xs font-medium text-muted-foreground">After</p><Json value={detail.new_value} /></div>
            </div>
          </div>
        )}
      </Dialog>
    </div>
  );
}
