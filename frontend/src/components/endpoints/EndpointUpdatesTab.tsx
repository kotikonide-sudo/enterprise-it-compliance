import { useState } from "react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { RemoteTable } from "@/components/common/RemoteTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { FilterSelect } from "@/components/common/SearchFilter";
import { formatDate, titleCase } from "@/lib/utils";
import type { UpdateItem } from "@/types";

export function EndpointUpdatesTab({ endpointId }: { endpointId: number }) {
  const [status, setStatus] = useState("");
  const [patchStatus, setPatchStatus] = useState("missing,failed,pending");
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Windows updates</CardTitle>
          <FilterSelect value={status} onChange={setStatus} placeholder="All statuses"
            options={[{ value: "pending,failed,awaiting_reboot,downloading", label: "Outstanding" }, { value: "installed", label: "Installed" }, { value: "failed", label: "Failed" }]} />
        </CardHeader>
        <RemoteTable<UpdateItem>
          path={`/endpoints/${endpointId}/updates`}
          params={{ status }}
          columns={[
            { key: "kb_article", header: "KB", className: "font-mono text-xs" },
            { key: "title", header: "Title", className: "max-w-md" },
            { key: "classification", header: "Class", render: (u) => titleCase(u.classification) },
            { key: "severity", header: "Severity", render: (u) => <StatusBadge value={u.severity} /> },
            { key: "status", header: "Status", render: (u) => <StatusBadge value={u.status} /> },
            { key: "install_date", header: "Installed", render: (u) => <span className="text-xs">{formatDate(u.install_date, "yyyy-MM-dd")}</span> },
            { key: "failure_reason", header: "Failure", className: "max-w-xs truncate text-xs text-red-600" },
          ]}
        />
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Security patches</CardTitle>
          <FilterSelect value={patchStatus} onChange={setPatchStatus} placeholder="All"
            options={[{ value: "missing,failed,pending", label: "Outstanding" }, { value: "installed", label: "Installed" }]} />
        </CardHeader>
        <RemoteTable<any>
          path={`/endpoints/${endpointId}/patches`}
          params={{ status: patchStatus }}
          columns={[
            { key: "patch_identifier", header: "Patch", className: "font-mono text-xs" },
            { key: "title", header: "Title", className: "max-w-md" },
            { key: "severity", header: "Severity", render: (p) => <StatusBadge value={p.severity} /> },
            { key: "status", header: "Status", render: (p) => <StatusBadge value={p.status} /> },
            { key: "detected_at", header: "Detected", render: (p) => <span className="text-xs">{formatDate(p.detected_at, "yyyy-MM-dd")}</span> },
            { key: "failure_reason", header: "Failure", className: "max-w-xs truncate text-xs text-red-600" },
          ]}
        />
      </Card>
    </div>
  );
}
