import { Link } from "react-router-dom";
import { Card } from "@/components/ui/card";
import { DataTable } from "@/components/common/DataTable";
import { StatusBadge, BoolBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { useGet } from "@/hooks/useApi";
import { CATEGORY_LABELS } from "@/lib/constants";
import { timeAgo } from "@/lib/utils";

interface EffectivePolicy {
  policy_id: number;
  policy_identifier: string;
  name: string;
  category: string;
  enforcement_mode: string;
  version: number;
  is_compliant: boolean | null;
  checked_at?: string;
  enforcement_status: string;
  enforcement_message?: string;
}

export function EndpointPoliciesTab({ endpointId }: { endpointId: number }) {
  const { data, isLoading } = useGet<EffectivePolicy[]>(`/endpoints/${endpointId}/policies`);
  return (
    <Card>
      <DataTable
        rows={data?.map((p) => ({ ...p, id: p.policy_id }))}
        loading={isLoading}
        empty={<EmptyState title="No policies apply" description="No deployed policy targets this endpoint, or it has an approved exception." />}
        columns={[
          { key: "name", header: "Policy", render: (p) => <Link to={`/policies/${p.policy_id}`} className="font-medium text-primary hover:underline">{p.name}</Link> },
          { key: "category", header: "Category", render: (p) => CATEGORY_LABELS[p.category] ?? p.category },
          { key: "enforcement_mode", header: "Mode", render: (p) => <StatusBadge value={p.enforcement_mode} /> },
          { key: "is_compliant", header: "Compliant", render: (p) => p.is_compliant === null ? <span className="text-xs text-muted-foreground">Not reported</span> : <BoolBadge value={p.is_compliant} /> },
          { key: "enforcement_status", header: "Enforcement", render: (p) => <StatusBadge value={p.enforcement_status} /> },
          { key: "enforcement_message", header: "Detail", className: "max-w-xs truncate text-xs text-muted-foreground" },
          { key: "checked_at", header: "Checked", render: (p) => <span className="text-xs">{timeAgo(p.checked_at)}</span> },
        ]}
      />
    </Card>
  );
}
