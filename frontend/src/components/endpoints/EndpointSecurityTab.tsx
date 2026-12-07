import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DetailList } from "@/components/common/DetailList";
import { BoolBadge, StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { formatDate, timeAgo, titleCase } from "@/lib/utils";
import type { EndpointSummary } from "@/types";

export function EndpointSecurityTab({ summary }: { summary: EndpointSummary }) {
  const { antivirus: av, firewall: fw, security: sec } = summary;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader><CardTitle>Antivirus</CardTitle>{av && <BoolBadge value={av.is_compliant} yes="Compliant" no="Non-compliant" />}</CardHeader>
        <CardContent>
          {!av ? <EmptyState title="Not reported yet" /> : (
            <DetailList items={[
              ["Product", av.product_name], ["Version", av.product_version],
              ["Installed", <BoolBadge value={av.is_installed} />], ["Real-time protection", <BoolBadge value={av.real_time_protection} yes="On" no="Off" />],
              ["Service", <StatusBadge value={av.service_status} />], ["Engine", av.engine_version],
              ["Definitions", av.definition_version], ["Definitions date", av.definition_date && `${formatDate(av.definition_date, "yyyy-MM-dd")} (${timeAgo(av.definition_date)})`],
              ["Last scan", av.last_scan_date && `${titleCase(av.last_scan_type)} · ${timeAgo(av.last_scan_date)}`],
              ["Active threats", <span className={av.threats_detected ? "font-semibold text-red-600" : ""}>{av.threats_detected}</span>],
            ]} />
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Firewall</CardTitle>{fw && <BoolBadge value={fw.is_compliant} yes="Compliant" no="Non-compliant" />}</CardHeader>
        <CardContent>
          {!fw ? <EmptyState title="Not reported yet" /> : (
            <DetailList items={[
              ["Domain profile", <BoolBadge value={fw.domain_profile_enabled} yes="On" no="Off" />], ["Domain inbound", fw.domain_inbound_action],
              ["Private profile", <BoolBadge value={fw.private_profile_enabled} yes="On" no="Off" />], ["Private inbound", fw.private_inbound_action],
              ["Public profile", <BoolBadge value={fw.public_profile_enabled} yes="On" no="Off" />], ["Public inbound", fw.public_inbound_action],
              ["Checked", timeAgo(fw.checked_at)],
            ]} />
          )}
        </CardContent>
      </Card>
      <Card className="lg:col-span-2">
        <CardHeader><CardTitle>Encryption & hardening</CardTitle>{sec && <BoolBadge value={sec.is_compliant} yes="Compliant" no="Non-compliant" />}</CardHeader>
        <CardContent>
          {!sec ? <EmptyState title="Not reported yet" /> : (
            <DetailList columns={3} items={[
              ["BitLocker", <StatusBadge value={sec.bitlocker_status} />],
              ["Encryption progress", `${sec.bitlocker_percentage}%`], ["Method", sec.encryption_method],
              ["TPM", sec.tpm_present ? <span><BoolBadge value={sec.tpm_enabled} yes="Enabled" no="Disabled" /> {sec.tpm_version && <span className="text-xs text-muted-foreground">v{sec.tpm_version}</span>}</span> : <BoolBadge value={false} no="Not present" />],
              ["Secure Boot", <BoolBadge value={sec.secure_boot_enabled} yes="On" no="Off" />], ["UEFI", <BoolBadge value={sec.uefi_enabled} />],
              ["LAPS", <BoolBadge value={sec.laps_configured} yes="Configured" no="Not configured" />],
              ["Screen lock", sec.screen_lock_timeout ? `${Math.round(sec.screen_lock_timeout / 60)} min` : <BoolBadge value={false} no="Disabled" />],
              ["Local administrators", (sec.local_admin_accounts ?? []).join(", ")],
            ]} />
          )}
        </CardContent>
      </Card>
    </div>
  );
}
