import { useState } from "react";
import { Link } from "react-router-dom";
import { Pie, PieChart, ResponsiveContainer, Tooltip, Cell, Legend } from "recharts";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { ChartCard, tooltipStyle } from "@/components/common/ChartCard";
import { RemoteTable } from "@/components/common/RemoteTable";
import { BoolBadge, StatusBadge } from "@/components/common/StatusBadge";
import { FilterBar, FilterSelect, SearchInput } from "@/components/common/SearchFilter";
import { ExportButton } from "@/components/common/ExportButton";
import { BulkActionBar } from "@/components/common/BulkActionBar";
import { useGet, useSend } from "@/hooks/useApi";
import { useDebounce } from "@/hooks/useDebounce";
import { useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/utils";

interface Overview {
  total_reporting: number; encrypted: number; encrypting: number; not_encrypted: number; suspended: number;
  tpm_ready: number; secure_boot: number; laps_configured: number; excessive_admins: number; screen_lock_compliant: number;
  bitlocker_exempt: number; bitlocker_not_required: number;
}

export default function SecurityPage() {
  const { data: o, isLoading } = useGet<Overview>("/security/overview");
  const { data: settings } = useGet<Record<string, any>>("/settings/effective", undefined, { staleTime: 300_000 });
  const maxAdmins = Number(settings?.max_local_admins ?? 2);
  const [bitlocker, setBitlocker] = useState("");
  const [issue, setIssue] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const q = useDebounce(search);
  const { can } = useAuth();
  const canWrite = can("security", "write");
  const action = useSend("post", "/security/bitlocker", { onSuccess: () => setSelected(new Set()) });
  const pct = (n?: number) => (o?.total_reporting ? `${Math.round(((n ?? 0) / o.total_reporting) * 100)}% of fleet` : undefined);
  const pie = [
    { name: "Encrypted", value: o?.encrypted ?? 0, color: "#10b981" },
    { name: "Encrypting", value: o?.encrypting ?? 0, color: "#3b82f6" },
    { name: "Suspended", value: o?.suspended ?? 0, color: "#f59e0b" },
    { name: "Not encrypted", value: o?.not_encrypted ?? 0, color: "#ef4444" },
    { name: "Not required", value: o?.bitlocker_not_required ?? 0, color: "#94a3b8" },
  ].filter((p) => p.value > 0);

  return (
    <div className="space-y-5">
      <PageHeader title="Device Security" description="BitLocker, TPM, Secure Boot, local administrators, LAPS and screen lock." />
      <StatGrid>
        <StatCard label="Encrypted" value={o?.encrypted ?? 0} sub={pct(o?.encrypted)} accent="green" loading={isLoading} />
        <StatCard label="Not encrypted" value={(o?.not_encrypted ?? 0) + (o?.suspended ?? 0)} accent={(o?.not_encrypted ?? 0) + (o?.suspended ?? 0) ? "red" : "default"}
          sub={o?.bitlocker_not_required ? `+${o.bitlocker_not_required} where not required` : undefined} loading={isLoading} />
        <StatCard label="TPM ready" value={o?.tpm_ready ?? 0} sub={pct(o?.tpm_ready)} loading={isLoading} />
        <StatCard label="Secure Boot" value={o?.secure_boot ?? 0} sub={pct(o?.secure_boot)} loading={isLoading} />
        <StatCard label="LAPS configured" value={o?.laps_configured ?? 0} sub={pct(o?.laps_configured)} loading={isLoading} />
        <StatCard label="Too many admins" value={o?.excessive_admins ?? 0} accent={o?.excessive_admins ? "amber" : "default"} loading={isLoading} />
      </StatGrid>
      <div className="grid gap-4 xl:grid-cols-4">
        <ChartCard title="BitLocker status" loading={isLoading} height={240}>
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie data={pie} dataKey="value" nameKey="name" innerRadius={45} outerRadius={75} paddingAngle={2}>
                {pie.map((p) => <Cell key={p.name} fill={p.color} />)}
              </Pie>
              <Tooltip {...tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>
        <Card className="xl:col-span-3">
          <FilterBar actions={<ExportButton path="/security/export" params={{ bitlocker_status: bitlocker || undefined, issue: issue || undefined, search: q || undefined }} />}>
            <SearchInput value={search} onChange={setSearch} placeholder="Computer…" />
            <FilterSelect value={bitlocker} onChange={setBitlocker} placeholder="Any BitLocker state"
              options={[{ value: "encrypted", label: "Encrypted" }, { value: "encrypting", label: "Encrypting" }, { value: "decrypted,unknown", label: "Not encrypted" }, { value: "suspended", label: "Suspended" }]} />
            <FilterSelect value={issue} onChange={setIssue} placeholder="Any issue"
              options={[{ value: "bitlocker_exempt", label: "BitLocker not required" }, { value: "no_tpm", label: "No TPM" }, { value: "no_secure_boot", label: "Secure Boot off" }, { value: "no_laps", label: "No LAPS" }, { value: "screen_lock", label: "Screen lock non-compliant" }]} />
          </FilterBar>
          {canWrite && (
            <BulkActionBar count={selected.size} onClear={() => setSelected(new Set())}>
              <Button size="sm" variant="outline" loading={action.isPending} onClick={() => action.mutate({ endpoint_ids: [...selected], action: "enable" })}>Enable BitLocker</Button>
              <Button size="sm" variant="outline" onClick={() => action.mutate({ endpoint_ids: [...selected], action: "resume" })}>Resume protection</Button>
            </BulkActionBar>
          )}
          <RemoteTable<any>
            path="/security"
            params={{ bitlocker_status: bitlocker, issue, search: q }}
            selectable={canWrite}
            selected={selected}
            onSelectedChange={setSelected}
            selectKey={(r) => r.endpoint_id}
            columns={[
              { key: "computer_name", header: "Endpoint", render: (s) => <Link to={`/endpoints/${s.endpoint_id}?tab=security`} className="font-medium text-primary hover:underline">{s.computer_name}</Link> },
              { key: "bitlocker_status", header: "BitLocker", render: (s) => <span className="flex items-center gap-1"><StatusBadge value={s.bitlocker_status} />{s.bitlocker_status === "encrypting" && <span className="text-xs">{s.bitlocker_percentage}%</span>}{s.bitlocker_exempt && <span className="text-xs text-muted-foreground" title="Matches a BitLocker exemption in Settings > Compliance">not required</span>}</span> },
              { key: "tpm", header: "TPM", render: (s) => <BoolBadge value={s.tpm_present && s.tpm_enabled} /> },
              { key: "secure_boot_enabled", header: "Secure Boot", render: (s) => <BoolBadge value={s.secure_boot_enabled} /> },
              { key: "laps_configured", header: "LAPS", render: (s) => <BoolBadge value={s.laps_configured} /> },
              { key: "admins", header: "Local admins", render: (s) => <span className={cn("tabular-nums", s.local_admin_accounts.length > maxAdmins && "font-semibold text-amber-600")} title={s.local_admin_accounts.join(", ")}>{s.local_admin_accounts.length}</span> },
              { key: "screen_lock_timeout", header: "Screen lock", render: (s) => s.screen_lock_timeout ? `${Math.round(s.screen_lock_timeout / 60)}m` : <span className="text-red-600">Off</span> },
              { key: "is_compliant", header: "Compliant", render: (s) => <BoolBadge value={s.is_compliant} /> },
            ]}
          />
        </Card>
      </div>
    </div>
  );
}
