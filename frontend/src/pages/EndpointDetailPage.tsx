import { useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Pencil, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Tabs } from "@/components/ui/tabs";
import { Alert } from "@/components/ui/alert";
import { StatusBadge } from "@/components/common/StatusBadge";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EndpointForm } from "@/components/endpoints/EndpointForm";
import { CommandMenu } from "@/components/endpoints/CommandMenu";
import { EndpointOverviewTab } from "@/components/endpoints/EndpointOverviewTab";
import { EndpointPoliciesTab } from "@/components/endpoints/EndpointPoliciesTab";
import { EndpointUpdatesTab } from "@/components/endpoints/EndpointUpdatesTab";
import { EndpointSecurityTab } from "@/components/endpoints/EndpointSecurityTab";
import { EndpointSoftwareTab } from "@/components/endpoints/EndpointSoftwareTab";
import { EndpointEventsTab } from "@/components/endpoints/EndpointEventsTab";
import { EndpointHistoryTab } from "@/components/endpoints/EndpointHistoryTab";
import { useEndpointSummary } from "@/hooks/useEndpoints";
import { useGet, useSend } from "@/hooks/useApi";
import { useAuth } from "@/hooks/useAuth";
import { errorMessage } from "@/lib/api";
import { timeAgo } from "@/lib/utils";

const TABS = [
  { value: "overview", label: "Overview" },
  { value: "policies", label: "Policies" },
  { value: "updates", label: "Updates & Patches" },
  { value: "security", label: "Security" },
  { value: "software", label: "Software" },
  { value: "events", label: "Events" },
  { value: "history", label: "History" },
];

export default function EndpointDetailPage() {
  const id = Number(useParams().id);
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "overview";
  const navigate = useNavigate();
  const { can } = useAuth();
  const { data: summary, isLoading, error } = useEndpointSummary(id);
  const { data: settings } = useGet<Record<string, any>>("/settings/effective", undefined, { staleTime: 300_000 });
  const threshold = Number(settings?.compliance_threshold ?? 80);
  const [editOpen, setEditOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const decommission = useSend("delete", `/endpoints/${id}`, { invalidate: ["/endpoints"], onSuccess: () => navigate("/endpoints") });

  if (isLoading) return <LoadingSpinner />;
  if (error || !summary) return <Alert tone="error" title="Couldn't load endpoint">{errorMessage(error)}</Alert>;
  const e = summary.endpoint;
  const canWrite = can("endpoints", "write") && e.status !== "decommissioned";

  return (
    <div className="space-y-4">
      <PageHeader
        crumbs={[{ label: "Endpoints", to: "/endpoints" }, { label: e.computer_name }]}
        title={e.computer_name}
        description={<span className="flex flex-wrap items-center gap-2"><StatusBadge value={e.status} /> Last seen {timeAgo(e.last_checkin)} · {e.operating_system ?? "Unknown OS"}</span>}
        actions={canWrite && (
          <>
            <CommandMenu endpointIds={[id]} />
            <Button variant="outline" size="sm" onClick={() => setEditOpen(true)}><Pencil className="h-4 w-4" /> Edit</Button>
            <Button variant="outline" size="sm" className="text-red-600" onClick={() => setConfirmOpen(true)}><Trash2 className="h-4 w-4" /> Decommission</Button>
          </>
        )}
      />
      {e.status === "decommissioned" && <Alert tone="warning">This endpoint is decommissioned. Its agent token is revoked; history is kept for audit.</Alert>}
      <Tabs tabs={TABS} value={tab} onChange={(v) => setSp({ tab: v }, { replace: true })} />
      {tab === "overview" && <EndpointOverviewTab summary={summary} threshold={threshold} />}
      {tab === "policies" && <EndpointPoliciesTab endpointId={id} />}
      {tab === "updates" && <EndpointUpdatesTab endpointId={id} />}
      {tab === "security" && <EndpointSecurityTab summary={summary} />}
      {tab === "software" && <EndpointSoftwareTab endpointId={id} />}
      {tab === "events" && <EndpointEventsTab endpointId={id} />}
      {tab === "history" && <EndpointHistoryTab endpointId={id} threshold={threshold} />}
      <EndpointForm open={editOpen} onClose={() => setEditOpen(false)} endpoint={e} />
      <ConfirmDialog
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        title="Decommission endpoint?"
        message={`${e.computer_name} will be hidden from lists, its open alerts closed and its agent token revoked. History is retained.`}
        confirmLabel="Decommission"
        destructive
        loading={decommission.isPending}
        onConfirm={() => decommission.mutate(undefined)}
      />
    </div>
  );
}
