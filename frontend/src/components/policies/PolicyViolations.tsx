import { useState } from "react";
import { Link } from "react-router-dom";
import { RemoteTable } from "@/components/common/RemoteTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { FilterBar, FilterSelect, toOptions } from "@/components/common/SearchFilter";
import { EmptyState } from "@/components/common/EmptyState";
import { CATEGORY_LABELS, POLICY_CATEGORIES } from "@/lib/constants";
import { timeAgo } from "@/lib/utils";
import type { PolicyResult } from "@/types";

export function PolicyViolationsList({ policyId }: { policyId?: number }) {
  const [category, setCategory] = useState("");
  const path = policyId ? `/policies/${policyId}/results` : "/policies/violations";
  const params = policyId ? { is_compliant: false } : { category };
  return (
    <>
      {!policyId && (
        <FilterBar>
          <FilterSelect value={category} onChange={setCategory} options={toOptions(POLICY_CATEGORIES, (c) => CATEGORY_LABELS[c])} placeholder="All categories" />
        </FilterBar>
      )}
      <RemoteTable<PolicyResult>
        path={path}
        params={params}
        empty={<EmptyState title="No violations" description="Every reporting endpoint is compliant." />}
        columns={[
          { key: "computer_name", header: "Endpoint", render: (r) => <Link to={`/endpoints/${r.endpoint_id}?tab=policies`} className="font-medium text-primary hover:underline">{r.computer_name}</Link> },
          ...(policyId ? [] : [{ key: "policy_name", header: "Policy", render: (r: PolicyResult) => <Link to={`/policies/${r.policy_id}`} className="hover:underline">{r.policy_name}</Link> }]),
          { key: "enforcement_status", header: "Enforcement", render: (r) => <StatusBadge value={r.enforcement_status} /> },
          { key: "enforcement_message", header: "Detail", className: "max-w-md text-xs text-muted-foreground" },
          { key: "checked_at", header: "Checked", render: (r) => <span className="text-xs">{timeAgo(r.checked_at)}</span> },
        ]}
      />
    </>
  );
}
