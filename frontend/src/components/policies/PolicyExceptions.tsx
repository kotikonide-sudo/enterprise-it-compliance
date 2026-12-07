import { Link } from "react-router-dom";
import { Check, X } from "lucide-react";
import { useState } from "react";
import { DataTable } from "@/components/common/DataTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { FilterBar, FilterSelect } from "@/components/common/SearchFilter";
import { EmptyState } from "@/components/common/EmptyState";
import { Button } from "@/components/ui/button";
import { useGet, useSend } from "@/hooks/useApi";
import { useAuth } from "@/hooks/useAuth";
import { formatDate } from "@/lib/utils";
import type { PolicyException } from "@/types";

export function PolicyExceptions() {
  const [status, setStatus] = useState("pending");
  const { data, isLoading } = useGet<PolicyException[]>("/policies/exceptions", { status });
  const { can } = useAuth();
  const decide = useSend<{ id: number; approve: boolean }>("post", (v) => `/policies/exceptions/${v.id}/decision`, {
    invalidate: ["/policies"],
    success: (r: PolicyException) => `Exception ${r.status}`,
  });
  return (
    <>
      <FilterBar>
        <FilterSelect value={status} onChange={setStatus} placeholder="All statuses"
          options={["pending", "approved", "rejected", "expired"].map((s) => ({ value: s, label: s[0].toUpperCase() + s.slice(1) }))} />
      </FilterBar>
      <DataTable
        rows={data}
        loading={isLoading}
        empty={<EmptyState title="No exceptions" description="Exception requests appear here for approval." />}
        columns={[
          { key: "policy_id", header: "Policy", render: (e) => <Link to={`/policies/${e.policy_id}`} className="text-primary hover:underline">#{e.policy_id}</Link> },
          { key: "endpoint_id", header: "Endpoint", render: (e) => <Link to={`/endpoints/${e.endpoint_id}`} className="text-primary hover:underline">#{e.endpoint_id}</Link> },
          { key: "reason", header: "Reason", className: "max-w-md" },
          { key: "status", header: "Status", render: (e) => <StatusBadge value={e.status} /> },
          { key: "expires_at", header: "Expires", render: (e) => <span className="text-xs">{e.expires_at ? formatDate(e.expires_at, "yyyy-MM-dd") : "Never"}</span> },
          { key: "created_at", header: "Requested", render: (e) => <span className="text-xs">{formatDate(e.created_at)}</span> },
          {
            key: "actions", header: "",
            render: (e) => e.status === "pending" && can("policies", "write") && (
              <div className="flex gap-1">
                {/* decide's body is {id, approve}; backend ignores the extra id field */}
                <Button size="sm" variant="outline" onClick={() => decide.mutate({ id: e.id, approve: true })}><Check className="h-4 w-4 text-emerald-600" /> Approve</Button>
                <Button size="sm" variant="outline" onClick={() => decide.mutate({ id: e.id, approve: false })}><X className="h-4 w-4 text-red-600" /> Reject</Button>
              </div>
            ),
          },
        ]}
      />
    </>
  );
}
