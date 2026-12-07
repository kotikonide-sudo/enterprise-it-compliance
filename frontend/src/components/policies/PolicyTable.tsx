import { useNavigate } from "react-router-dom";
import { DataTable } from "@/components/common/DataTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { CATEGORY_LABELS } from "@/lib/constants";
import { formatDate } from "@/lib/utils";
import type { Paginated, Policy } from "@/types";

export function PolicyTable({ data, loading, onPageChange }: { data?: Paginated<Policy>; loading: boolean; onPageChange: (p: number) => void }) {
  const navigate = useNavigate();
  return (
    <DataTable
      rows={data?.items}
      loading={loading}
      page={data?.page}
      pages={data?.pages}
      total={data?.total}
      onPageChange={onPageChange}
      onRowClick={(p) => navigate(`/policies/${p.id}`)}
      columns={[
        {
          key: "name", header: "Policy",
          render: (p) => (
            <div>
              <p className="font-medium">{p.name} {!p.is_enabled && <Badge tone="gray">Disabled</Badge>}</p>
              <p className="font-mono text-xs text-muted-foreground">{p.policy_id} · v{p.version}</p>
            </div>
          ),
        },
        { key: "category", header: "Category", render: (p) => CATEGORY_LABELS[p.category] ?? p.category },
        { key: "enforcement_mode", header: "Mode", render: (p) => <StatusBadge value={p.enforcement_mode} /> },
        { key: "deployment_status", header: "Deployment", render: (p) => <StatusBadge value={p.deployment_status} /> },
        { key: "priority", header: "Priority", className: "tabular-nums" },
        { key: "updated_at", header: "Updated", render: (p) => <span className="text-xs text-muted-foreground">{formatDate(p.updated_at)}</span> },
      ]}
    />
  );
}
