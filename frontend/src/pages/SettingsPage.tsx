import { useEffect, useState } from "react";
import { Plus, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Field } from "@/components/ui/label";
import { Tabs } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Alert } from "@/components/ui/alert";
import { DataTable } from "@/components/common/DataTable";
import { DetailList } from "@/components/common/DetailList";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { useGet, useSend } from "@/hooks/useApi";
import { useAuth } from "@/hooks/useAuth";
import { CATEGORY_LABELS } from "@/lib/constants";
import { formatDate, toNumber } from "@/lib/utils";

type Settings = Record<string, any>;
interface Weight { id: number; category: string; weight: string; threshold: string; is_enabled: boolean }
interface AgentVersion { id: number; version: string; download_url?: string; release_notes?: string; is_current: boolean; is_mandatory: boolean; released_at?: string }
interface SystemInfo { version: string; environment: string; database: string; python_version: string; uptime_seconds: number; endpoint_count: number; user_count: number; policy_count: number; current_agent_version?: string }

/** A group of numeric/boolean/list settings saved together. */
function SettingsForm({ title, description, fields, settings, canWrite }: {
  title: string; description?: string; settings: Settings; canWrite: boolean;
  fields: { key: string; label: string; hint?: string; type?: "number" | "bool" | "list" | "text" }[];
}) {
  const [draft, setDraft] = useState<Settings>({});
  useEffect(() => setDraft(Object.fromEntries(fields.map((f) => [f.key, f.type === "list" ? (settings[f.key] ?? []).join(", ") : settings[f.key]]))), [settings]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = useSend("put", "/settings", { invalidate: ["/settings", "/compliance"], success: `${title} saved` });
  const submit = () => save.mutate({
    settings: Object.fromEntries(fields.map((f) => [f.key,
      f.type === "list" ? String(draft[f.key] ?? "").split(",").map((s) => s.trim()).filter(Boolean)
      : f.type === "bool" ? !!draft[f.key]
      : f.type === "text" ? draft[f.key]
      : Number(draft[f.key])])),
  });
  return (
    <Card>
      <CardHeader><div><CardTitle>{title}</CardTitle>{description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}</div></CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          {fields.map((f) => f.type === "bool" ? (
            <div key={f.key} className="flex items-end pb-1"><Switch checked={!!draft[f.key]} disabled={!canWrite} onChange={(v) => setDraft({ ...draft, [f.key]: v })} label={f.label} /></div>
          ) : (
            <Field key={f.key} label={f.label} hint={f.hint} className={f.type === "list" ? "sm:col-span-2" : undefined}>
              <Input type={f.type === "list" || f.type === "text" ? "text" : "number"} disabled={!canWrite} value={draft[f.key] ?? ""} onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })} />
            </Field>
          ))}
        </div>
        {canWrite && <Button size="sm" loading={save.isPending} onClick={submit}>Save</Button>}
      </CardContent>
    </Card>
  );
}

function ComplianceWeights({ canWrite }: { canWrite: boolean }) {
  const { data } = useGet<Weight[]>("/compliance/weights");
  const [rows, setRows] = useState<Weight[]>([]);
  useEffect(() => { if (data) setRows(data); }, [data]);
  const save = useSend("put", "/compliance/weights", { invalidate: ["/compliance"], success: "Weights saved" });
  const recalc = useSend("post", "/compliance/recalculate", { invalidate: ["/compliance", "/endpoints"] });
  const total = rows.filter((r) => r.is_enabled).reduce((s, r) => s + toNumber(r.weight), 0);
  const set = (i: number, patch: Partial<Weight>) => setRows(rows.map((r, j) => (i === j ? { ...r, ...patch } : r)));
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Compliance scoring</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">Overall score = weighted average of enabled categories that have data. Weights are relative; they don't need to sum to 100.</p>
        </div>
      </CardHeader>
      <DataTable
        rows={rows}
        columns={[
          { key: "category", header: "Category", render: (r) => <span className="font-medium">{CATEGORY_LABELS[r.category] ?? r.category}</span> },
          { key: "weight", header: "Weight", render: (r) => {
            const i = rows.indexOf(r);
            return <div className="flex items-center gap-2"><Input className="h-8 w-20" type="number" min={0} max={100} disabled={!canWrite} value={r.weight} onChange={(e) => set(i, { weight: e.target.value })} /><span className="text-xs text-muted-foreground">{total && r.is_enabled ? `${((toNumber(r.weight) / total) * 100).toFixed(0)}%` : ""}</span></div>;
          } },
          { key: "threshold", header: "Pass threshold", render: (r) => <Input className="h-8 w-20" type="number" min={0} max={100} disabled={!canWrite} value={r.threshold} onChange={(e) => set(rows.indexOf(r), { threshold: e.target.value })} /> },
          { key: "is_enabled", header: "Counted", render: (r) => <Switch checked={r.is_enabled} disabled={!canWrite} onChange={(v) => set(rows.indexOf(r), { is_enabled: v })} /> },
        ]}
      />
      {canWrite && (
        <div className="flex gap-2 border-t p-3">
          <Button size="sm" loading={save.isPending} onClick={() => save.mutate(rows.map((r) => ({ category: r.category, weight: toNumber(r.weight), threshold: toNumber(r.threshold), is_enabled: r.is_enabled })))}>Save weights</Button>
          <Button size="sm" variant="outline" loading={recalc.isPending} onClick={() => recalc.mutate(undefined)}><RefreshCw className="h-4 w-4" /> Recalculate all scores</Button>
        </div>
      )}
    </Card>
  );
}

function AgentVersions({ canWrite, settings }: { canWrite: boolean; settings: Settings }) {
  const { data, isLoading } = useGet<AgentVersion[]>("/settings/agent-versions");
  const [form, setForm] = useState<{ version: string; download_url: string; release_notes: string; is_current: boolean; is_mandatory: boolean } | null>(null);
  const add = useSend("post", "/settings/agent-versions", { invalidate: ["/settings"], success: "Version added", onSuccess: () => setForm(null) });
  const current = useSend<{ id: number }>("post", (v) => `/settings/agent-versions/${v.id}/make-current`, { invalidate: ["/settings"], success: "Current version updated" });
  return (
    <div className="space-y-4">
      <SettingsForm title="Agent behaviour" settings={settings} canWrite={canWrite} fields={[
        { key: "agent_checkin_interval", label: "Check-in interval (seconds)", hint: "How often agents report in. 300 = 5 min." },
        { key: "offline_threshold_minutes", label: "Mark offline after (minutes)" },
      ]} />
      <Card>
        <CardHeader>
          <div><CardTitle>Agent versions</CardTitle><p className="mt-0.5 text-xs text-muted-foreground">Agents on a different version are told to update on their next check-in.</p></div>
          {canWrite && <Button size="sm" variant="outline" onClick={() => setForm({ version: "", download_url: "", release_notes: "", is_current: true, is_mandatory: false })}><Plus className="h-4 w-4" /> Publish version</Button>}
        </CardHeader>
        <DataTable
          rows={data}
          loading={isLoading}
          columns={[
            { key: "version", header: "Version", render: (v) => <span className="font-mono">{v.version} {v.is_current && <Badge tone="green">Current</Badge>} {v.is_mandatory && <Badge tone="red">Mandatory</Badge>}</span> },
            { key: "release_notes", header: "Notes", className: "max-w-md text-xs text-muted-foreground" },
            { key: "released_at", header: "Released", render: (v) => <span className="text-xs">{formatDate(v.released_at, "yyyy-MM-dd")}</span> },
            { key: "x", header: "", render: (v) => canWrite && !v.is_current && <Button size="sm" variant="ghost" onClick={() => current.mutate({ id: v.id })}>Make current</Button> },
          ]}
        />
      </Card>
      <Dialog open={!!form} onClose={() => setForm(null)} title="Publish agent version"
        footer={<><Button variant="outline" onClick={() => setForm(null)}>Cancel</Button><Button loading={add.isPending} disabled={!form?.version} onClick={() => add.mutate(form)}>Publish</Button></>}>
        {form && (
          <div className="space-y-3">
            <Field label="Version *"><Input value={form.version} onChange={(e) => setForm({ ...form, version: e.target.value })} placeholder="1.1.0" /></Field>
            <Field label="Download URL" hint="HTTPS URL to the signed agent package"><Input value={form.download_url} onChange={(e) => setForm({ ...form, download_url: e.target.value })} /></Field>
            <Field label="Release notes"><Textarea value={form.release_notes} onChange={(e) => setForm({ ...form, release_notes: e.target.value })} /></Field>
            <Switch checked={form.is_current} onChange={(v) => setForm({ ...form, is_current: v })} label="Make this the current version" />
            <Switch checked={form.is_mandatory} onChange={(v) => setForm({ ...form, is_mandatory: v })} label="Mandatory update" />
          </div>
        )}
      </Dialog>
    </div>
  );
}

function SystemInfoCard() {
  const { data, isLoading } = useGet<SystemInfo>("/settings/system-info");
  if (isLoading || !data) return <LoadingSpinner />;
  const h = Math.floor(data.uptime_seconds / 3600);
  return (
    <Card>
      <CardHeader><CardTitle>System information</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        {data.database === "sqlite" && <Alert tone="warning" title="Running on SQLite">Fine for evaluation. Use MySQL (DATABASE_URL) for production.</Alert>}
        <DetailList columns={3} items={[
          ["Application version", data.version], ["Environment", data.environment], ["Database", data.database],
          ["Python", data.python_version], ["Uptime", `${h}h ${Math.floor((data.uptime_seconds % 3600) / 60)}m`], ["Current agent", data.current_agent_version ?? "not published"],
          ["Endpoints", data.endpoint_count], ["Active users", data.user_count], ["Policies", data.policy_count],
        ]} />
      </CardContent>
    </Card>
  );
}

export default function SettingsPage() {
  const [tab, setTab] = useState("general");
  const { data: settings, isLoading } = useGet<Settings>("/settings/effective");
  const { can } = useAuth();
  const canWrite = can("settings", "write");

  return (
    <div className="space-y-4">
      <PageHeader title="Settings" description="System-wide configuration. Every change is recorded in the audit log." />
      <Tabs tabs={[
        { value: "general", label: "General" }, { value: "compliance", label: "Compliance" }, { value: "notifications", label: "Notifications" },
        { value: "agent", label: "Agent" }, { value: "system", label: "System info" },
      ]} value={tab} onChange={setTab} />
      {isLoading || !settings ? <LoadingSpinner /> : (
        <>
          {tab === "general" && (
            <div className="grid gap-4 xl:grid-cols-2">
              <SettingsForm title="Organization" settings={settings} canWrite={canWrite} fields={[
                { key: "organization_name", label: "Organization name", type: "text" },
                { key: "data_retention_days", label: "Telemetry retention (days)", hint: "Audit logs are kept twice as long." },
              ]} />
              <SettingsForm title="Sign-in security" settings={settings} canWrite={canWrite} fields={[
                { key: "max_failed_logins", label: "Failed attempts before lockout" },
                { key: "lockout_duration_minutes", label: "Lockout duration (minutes)" },
                { key: "session_timeout_minutes", label: "Session timeout (minutes)" },
              ]} />
            </div>
          )}
          {tab === "compliance" && (
            <div className="space-y-4">
              <SettingsForm title="Thresholds" settings={settings} canWrite={canWrite} fields={[
                { key: "compliance_threshold", label: "Compliant at or above (%)" },
                { key: "av_definition_max_age_days", label: "Max AV definition age (days)" },
                { key: "av_scan_max_age_days", label: "Max days since last AV scan" },
                { key: "max_local_admins", label: "Max local administrators" },
                { key: "screen_lock_max_seconds", label: "Max screen-lock timeout (seconds)" },
                { key: "bitlocker_exempt_names", label: "BitLocker not required on", type: "list",
                  hint: "Computer names, comma-separated; * matches anything. e.g. *WS* for desktops. Everything else (laptops) must be encrypted." },
                { key: "compliance_history_interval_minutes", label: "History sample interval (minutes)" },
              ]} />
              <ComplianceWeights canWrite={canWrite} />
            </div>
          )}
          {tab === "notifications" && (
            <SettingsForm title="Alert email" description="Critical and high alerts are emailed when enabled. Requires an Email integration." settings={settings} canWrite={canWrite} fields={[
              { key: "alert_email_enabled", label: "Email critical/high alerts", type: "bool" },
              { key: "alert_email_recipients", label: "Recipients", hint: "Comma-separated", type: "list" },
            ]} />
          )}
          {tab === "agent" && <AgentVersions canWrite={canWrite} settings={settings} />}
          {tab === "system" && <SystemInfoCard />}
        </>
      )}
    </div>
  );
}
