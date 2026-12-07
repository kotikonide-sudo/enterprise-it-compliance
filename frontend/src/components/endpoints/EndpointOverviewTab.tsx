import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DetailList } from "@/components/common/DetailList";
import { ComplianceScore, ScoreRing } from "@/components/common/ComplianceScore";
import { CATEGORY_LABELS } from "@/lib/constants";
import { formatDate, timeAgo, toNumber } from "@/lib/utils";
import type { EndpointSummary } from "@/types";

export function EndpointOverviewTab({ summary, threshold }: { summary: EndpointSummary; threshold: number }) {
  const e = summary.endpoint;
  const score = toNumber(e.compliance_score);
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="lg:col-span-1">
        <CardHeader><CardTitle>Compliance</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="flex justify-center"><ScoreRing score={score} threshold={threshold} /></div>
          <div className="space-y-2">
            {Object.entries(summary.category_scores).map(([cat, v]) => (
              <div key={cat} className="flex items-center justify-between gap-3 text-sm">
                <span className="text-muted-foreground">{CATEGORY_LABELS[cat] ?? cat}</span>
                <div className="w-36"><ComplianceScore score={v} threshold={threshold} /></div>
              </div>
            ))}
          </div>
          <div className="grid grid-cols-3 gap-2 border-t pt-3 text-center text-sm">
            <div><p className="text-lg font-semibold">{summary.pending_updates}</p><p className="text-xs text-muted-foreground">Pending updates</p></div>
            <div><p className="text-lg font-semibold">{summary.missing_patches}</p><p className="text-xs text-muted-foreground">Missing patches</p></div>
            <div><p className="text-lg font-semibold">{summary.open_alerts}</p><p className="text-xs text-muted-foreground">Open alerts</p></div>
          </div>
        </CardContent>
      </Card>
      <div className="space-y-4 lg:col-span-2">
        <Card>
          <CardHeader><CardTitle>Device</CardTitle></CardHeader>
          <CardContent>
            <DetailList
              columns={3}
              items={[
                ["Manufacturer", e.manufacturer], ["Model", e.model], ["Serial number", e.serial_number],
                ["Operating system", e.operating_system], ["Edition", e.windows_edition], ["Build", e.windows_build],
                ["IP address", e.ip_address && <span className="font-mono">{e.ip_address}</span>],
                ["MAC address", e.mac_address && <span className="font-mono">{e.mac_address}</span>],
                ["Domain", e.domain_name],
                ["Logged-in user", e.logged_in_user], ["Department", e.department?.name], ["Location", e.location],
                ["Asset tag", e.asset_tag],
                ["Groups", summary.groups.length ? <span className="flex flex-wrap gap-1">{summary.groups.map((g) => <Badge key={g.id} tone="blue">{g.name}</Badge>)}</span> : null],
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Agent</CardTitle></CardHeader>
          <CardContent>
            <DetailList
              columns={3}
              items={[
                ["Agent version", e.agent_version],
                ["Last check-in", e.last_checkin ? `${formatDate(e.last_checkin)} (${timeAgo(e.last_checkin)})` : "never"],
                ["Registered", formatDate(e.registration_date)],
                ["Agent ID", e.agent_id && <span className="font-mono text-xs">{e.agent_id}</span>],
              ]}
            />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
