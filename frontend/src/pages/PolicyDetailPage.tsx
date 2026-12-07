import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Copy, Pencil, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { StatCard } from "@/components/common/StatCard";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DetailList } from "@/components/common/DetailList";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { PolicyForm } from "@/components/policies/PolicyForm";
import { PolicyAssignment } from "@/components/policies/PolicyAssignment";
import { PolicyDeployment } from "@/components/policies/PolicyDeployment";
import { PolicyViolationsList } from "@/components/policies/PolicyViolations";
import { usePolicy } from "@/hooks/usePolicies";
import { useSend } from "@/hooks/useApi";
import { useAuth } from "@/hooks/useAuth";
import { errorMessage } from "@/lib/api";
import { CATEGORY_LABELS } from "@/lib/constants";
import { formatDate, titleCase } from "@/lib/utils";
import type { Policy } from "@/types";

export default function PolicyDetailPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const { can } = useAuth();
  const { data: policy, isLoading, error } = usePolicy(id);
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const clone = useSend<undefined, Policy>("post", `/policies/${id}/clone`, { invalidate: ["/policies"], success: "Policy cloned", onSuccess: (p) => navigate(`/policies/${p.id}`) });
  const del = useSend("delete", `/policies/${id}`, { invalidate: ["/policies"], onSuccess: () => navigate("/policies") });

  if (isLoading) return <LoadingSpinner />;
  if (error || !policy) return <Alert tone="error" title="Couldn't load policy">{errorMessage(error)}</Alert>;
  const canWrite = can("policies", "write");
  const reporting = policy.compliant_count + policy.non_compliant_count;

  return (
    <div className="space-y-4">
      <PageHeader
        crumbs={[{ label: "Policies", to: "/policies" }, { label: policy.name }]}
        title={policy.name}
        description={<span className="flex flex-wrap items-center gap-2"><span className="font-mono text-xs">{policy.policy_id}</span> · v{policy.version} · <StatusBadge value={policy.deployment_status} /> <StatusBadge value={policy.enforcement_mode} /></span>}
        actions={canWrite && (
          <>
            <Button variant="outline" size="sm" onClick={() => setEditOpen(true)}><Pencil className="h-4 w-4" /> Edit</Button>
            <Button variant="outline" size="sm" loading={clone.isPending} onClick={() => clone.mutate(undefined)}><Copy className="h-4 w-4" /> Clone</Button>
            <Button variant="outline" size="sm" className="text-red-600" onClick={() => setDeleteOpen(true)}><Trash2 className="h-4 w-4" /> Delete</Button>
          </>
        )}
      />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Targeted endpoints" value={policy.target_endpoint_count} />
        <StatCard label="Reporting" value={reporting} />
        <StatCard label="Compliant" value={policy.compliant_count} accent="green" />
        <StatCard label="Violations" value={policy.non_compliant_count} accent={policy.non_compliant_count ? "red" : "default"} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <PolicyDeployment policy={policy} canWrite={canWrite} />
        <Card>
          <CardHeader><CardTitle>Configuration</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <DetailList items={[
              ["Category", CATEGORY_LABELS[policy.category]], ["Priority", policy.priority],
              ["Enabled", policy.is_enabled ? "Yes" : "No"], ["Updated", formatDate(policy.updated_at)],
            ]} />
            {policy.description && <p className="text-sm text-muted-foreground">{policy.description}</p>}
            <div className="rounded-md bg-muted/50 p-3">
              <DetailList items={Object.entries(policy.settings).map(([k, v]) => [titleCase(k), typeof v === "boolean" ? (v ? "Yes" : "No") : String(v)])} />
            </div>
          </CardContent>
        </Card>
      </div>
      <PolicyAssignment policy={policy} canWrite={canWrite} />
      <Card>
        <CardHeader><CardTitle>Non-compliant endpoints</CardTitle></CardHeader>
        <PolicyViolationsList policyId={id} />
      </Card>
      <PolicyForm open={editOpen} onClose={() => setEditOpen(false)} policy={policy} />
      <ConfirmDialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="Delete policy?"
        message={policy.deployment_status === "deployed" ? "Deployed policies must be retired before they can be deleted." : `${policy.name} and its results will be permanently deleted.`}
        destructive
        confirmLabel="Delete"
        loading={del.isPending}
        onConfirm={() => del.mutate(undefined)}
      />
    </div>
  );
}
