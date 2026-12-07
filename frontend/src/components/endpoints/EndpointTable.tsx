import { useNavigate } from "react-router-dom";
import { DataTable, type Column } from "@/components/common/DataTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ComplianceScore } from "@/components/common/ComplianceScore";
import { timeAgo } from "@/lib/utils";
import type { Endpoint, Paginated } from "@/types";
import type { useListParams } from "@/hooks/useListParams";

interface Props {
  data?: Paginated<Endpoint>;
  loading: boolean;
  list: ReturnType<typeof useListParams>;
  threshold?: number;
  selected?: Set<number>;
  onSelectedChange?: (s: Set<number>) => void;
}

export function EndpointTable({ data, loading, list, threshold, selected, onSelectedChange }: Props) {
  const navigate = useNavigate();
  const columns: Column<Endpoint>[] = [
    {
      key: "computer_name", header: "Computer", sortable: true,
      render: (e) => (
        <div>
          <p className="font-medium">{e.computer_name}</p>
          <p className="text-xs text-muted-foreground">{e.asset_tag ?? e.serial_number ?? ""}</p>
        </div>
      ),
    },
    { key: "status", header: "Status", sortable: true, render: (e) => <StatusBadge value={e.status} /> },
    { key: "compliance_score", header: "Compliance", sortable: true, render: (e) => <ComplianceScore score={e.compliance_score} threshold={threshold} /> },
    { key: "department", header: "Department", render: (e) => e.department?.name ?? <span className="text-muted-foreground">—</span> },
    { key: "operating_system", header: "OS", sortable: true, className: "hidden lg:table-cell", render: (e) => <span className="text-xs">{e.operating_system ?? "—"} {e.windows_build && <span className="text-muted-foreground">({e.windows_build})</span>}</span> },
    { key: "ip_address", header: "IP", sortable: true, className: "hidden md:table-cell font-mono text-xs" },
    { key: "logged_in_user", header: "User", sortable: true, className: "hidden xl:table-cell text-xs" },
    { key: "last_checkin", header: "Last seen", sortable: true, render: (e) => <span className="text-xs text-muted-foreground">{timeAgo(e.last_checkin)}</span> },
  ];
  return (
    <DataTable
      columns={columns}
      rows={data?.items}
      loading={loading}
      page={data?.page}
      pages={data?.pages}
      total={data?.total}
      onPageChange={list.setPage}
      sortBy={list.sortBy}
      sortDir={list.sortDir}
      onSort={list.setSort}
      onRowClick={(e) => navigate(`/endpoints/${e.id}`)}
      selectable={!!onSelectedChange}
      selected={selected}
      onSelectedChange={onSelectedChange}
    />
  );
}
