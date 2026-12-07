import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { RemoteTable } from "@/components/common/RemoteTable";
import { StatusBadge, BoolBadge } from "@/components/common/StatusBadge";
import { formatDate, titleCase } from "@/lib/utils";
import type { Alert, USBEvent } from "@/types";

export function EndpointEventsTab({ endpointId }: { endpointId: number }) {
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader><CardTitle>Alerts</CardTitle></CardHeader>
        <RemoteTable<Alert>
          path="/alerts"
          params={{ endpoint_id: endpointId }}
          pageSize={10}
          columns={[
            { key: "severity", header: "Severity", render: (a) => <StatusBadge value={a.severity} /> },
            { key: "title", header: "Title" },
            { key: "status", header: "Status", render: (a) => <StatusBadge value={a.status} /> },
            { key: "created_at", header: "Raised", render: (a) => <span className="text-xs">{formatDate(a.created_at)}</span> },
            { key: "resolved_at", header: "Resolved", render: (a) => <span className="text-xs">{formatDate(a.resolved_at)}</span> },
          ]}
        />
      </Card>
      <Card>
        <CardHeader><CardTitle>USB device events</CardTitle></CardHeader>
        <RemoteTable<USBEvent>
          path={`/endpoints/${endpointId}/usb-events`}
          pageSize={10}
          columns={[
            { key: "event_time", header: "Time", render: (e) => <span className="text-xs">{formatDate(e.event_time)}</span> },
            { key: "device_name", header: "Device" },
            { key: "device_type", header: "Type", render: (e) => titleCase(e.device_type) },
            { key: "vid", header: "VID:PID", render: (e) => <span className="font-mono text-xs">{e.vendor_id}:{e.product_id}</span> },
            { key: "action", header: "Action", render: (e) => <StatusBadge value={e.action} /> },
            { key: "is_authorized", header: "Authorized", render: (e) => <BoolBadge value={e.is_authorized} /> },
            { key: "user_name", header: "User", className: "text-xs" },
          ]}
        />
      </Card>
    </div>
  );
}
