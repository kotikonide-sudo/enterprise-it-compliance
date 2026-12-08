import { useState } from "react";
import { Link } from "react-router-dom";
import { Plug, Plus, RefreshCw, Trash2, Zap } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Field } from "@/components/ui/label";
import { Alert } from "@/components/ui/alert";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { useGet, useSend } from "@/hooks/useApi";
import { useAuth } from "@/hooks/useAuth";
import { INTEGRATION_TYPES } from "@/lib/constants";
import { timeAgo, titleCase } from "@/lib/utils";
import type { Integration } from "@/types";

const SECRET = new Set(["password", "bind_password", "client_secret", "api_key", "token", "smtp_password", "secret"]);
// Optional fields shown alongside the required ones from the API
const OPTIONAL: Record<string, string[]> = {
  active_directory: ["windows_auth", "use_ssl", "start_tls", "verify_ssl", "port", "computer_filter", "sync_interval_hours", "allow_plaintext"],
  wsus: ["verify_ssl"],
  email: ["smtp_username", "smtp_password", "use_tls", "use_ssl"],
  syslog: ["protocol"],
  custom: ["api_key"],
};
const BOOL_FIELDS = new Set(["windows_auth", "use_ssl", "use_tls", "verify_ssl", "start_tls", "allow_plaintext"]);
const NUMBER_FIELDS = new Set(["port", "smtp_port", "sync_interval_hours"]);
// Switches the server treats as on when unset
const DEFAULT_ON = new Set(["verify_ssl"]);
const DEFAULTS: Record<string, Record<string, unknown>> = { active_directory: { use_ssl: true, verify_ssl: true } };
// With Windows sign-in, AD needs only these (the server's own Windows identity signs in; Windows finds a DC)
const WINDOWS_AUTH_FIELDS = ["windows_auth", "host", "base_dn", "computer_filter", "sync_interval_hours"];
const HINTS: Record<string, string> = {
  host: "Domain controller or domain name, e.g. corp.example.com",
  windows_auth: "Sign in as the account running this server (Kerberos, encrypted). No password stored; works without LDAPS",
  base_dn: "Where to look for computers: the domain or an OU, e.g. OU=Laptops,DC=corp,DC=example,DC=com. Separate several OUs with ;",
  bind_user: "Read-only service account, e.g. svc-compliance@corp.example.com",
  use_ssl: "LDAPS on port 636 (recommended)",
  start_tls: "Encrypt port 389 with StartTLS instead",
  verify_ssl: "Check the domain controller's certificate",
  computer_filter: "Optional extra LDAP filter, e.g. (operatingSystem=Windows 1*) for Windows 10 and 11 only",
  sync_interval_hours: "Default 6",
  allow_plaintext: "Lab only: sends the password unencrypted",
};
const DESCRIPTIONS: Record<string, string> = {
  active_directory: "Pull computer accounts from Active Directory (read-only) to find machines without an agent.",
  wsus: "Read approved updates from your WSUS server.",
  defender: "Pull alerts from Microsoft Defender for Endpoint.",
  intune: "Sync device inventory with Microsoft Intune (Graph API).",
  email: "SMTP server used for alert emails and scheduled reports.",
  syslog: "Forward alerts to a SIEM over syslog.",
  custom: "Generic HTTP endpoint.",
};

function IntegrationForm({ integration, types, onClose }: { integration: Integration | "new"; types: Record<string, string[]>; onClose: () => void }) {
  const isNew = integration === "new";
  const [name, setName] = useState(isNew ? "" : integration.name);
  const [type, setType] = useState(isNew ? "email" : integration.integration_type);
  const [enabled, setEnabled] = useState(isNew ? false : integration.is_enabled);
  const [config, setConfig] = useState<Record<string, unknown>>(isNew ? {} : integration.config);
  const save = useSend(isNew ? "post" : "put", isNew ? "/integrations" : `/integrations/${integration.id}`, { invalidate: ["/integrations"], success: "Integration saved", onSuccess: onClose });
  const windowsAuth = type === "active_directory" && !!config.windows_auth;
  const fields = windowsAuth ? WINDOWS_AUTH_FIELDS : [...(types[type] ?? []), ...(OPTIONAL[type] ?? [])];
  const required = new Set(windowsAuth ? ["base_dn"] : types[type] ?? []);

  return (
    <Dialog open onClose={onClose} size="lg" title={isNew ? "Add integration" : `Configure ${name}`} description={DESCRIPTIONS[type]}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={save.isPending} disabled={!name}
        onClick={() => { const sent = windowsAuth ? Object.fromEntries(Object.entries(config).filter(([k]) => WINDOWS_AUTH_FIELDS.includes(k))) : config; save.mutate(isNew ? { name, integration_type: type, config: sent, is_enabled: enabled } : { name, config: sent, is_enabled: enabled }); }}>Save</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Name *"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Type"><Select value={type} disabled={!isNew} onChange={(e) => { setType(e.target.value); setConfig(DEFAULTS[e.target.value] ?? {}); }} options={INTEGRATION_TYPES.map((t) => ({ value: t, label: titleCase(t) }))} /></Field>
        {fields.map((f) => BOOL_FIELDS.has(f) ? (
          <div key={f} className="flex flex-col justify-end gap-1 pb-1">
            <Switch checked={config[f] === undefined ? DEFAULT_ON.has(f) : !!config[f]} onChange={(v) => setConfig({ ...config, [f]: v })} label={titleCase(f)} />
            {HINTS[f] && type === "active_directory" && <p className="text-xs text-muted-foreground">{HINTS[f]}</p>}
          </div>
        ) : (
          <Field key={f} label={`${titleCase(f)}${required.has(f) ? " *" : ""}`} hint={SECRET.has(f) && !isNew ? "Leave as ******** to keep the stored value" : type === "active_directory" ? (windowsAuth && f === "host" ? "Optional: leave empty to let Windows pick a domain controller" : HINTS[f]) : undefined}>
            <Input type={SECRET.has(f) ? "password" : "text"} autoComplete="off" value={String(config[f] ?? "")}
              onChange={(e) => setConfig({ ...config, [f]: NUMBER_FIELDS.has(f) ? (e.target.value ? Number(e.target.value) : "") : e.target.value })} />
          </Field>
        ))}
        <div className="sm:col-span-2"><Switch checked={enabled} onChange={setEnabled} label="Enabled" /></div>
      </div>
    </Dialog>
  );
}

export default function IntegrationsPage() {
  const { data, isLoading } = useGet<Integration[]>("/integrations");
  const { data: types } = useGet<Record<string, string[]>>("/integrations/types", undefined, { staleTime: Infinity });
  const { can } = useAuth();
  const canWrite = can("integrations", "write");
  const [editing, setEditing] = useState<Integration | "new" | null>(null);
  const [deleting, setDeleting] = useState<Integration | null>(null);
  const [result, setResult] = useState<Record<number, { success: boolean; message: string }>>({});
  const test = useSend<{ id: number }, { success: boolean; message: string; status: string }>("post", (v) => `/integrations/${v.id}/test`, { invalidate: ["/integrations"] });
  const sync = useSend<{ id: number }, { success: boolean; message: string }>("post", (v) => `/integrations/${v.id}/sync`, { invalidate: ["/integrations", "/directory"] });
  const del = useSend("delete", `/integrations/${deleting?.id}`, { invalidate: ["/integrations"], success: "Integration removed", onSuccess: () => setDeleting(null) });

  return (
    <div className="space-y-4">
      <PageHeader title="Integrations" description="Connections to directory, update, security and notification services. Secrets are encrypted at rest."
        actions={canWrite && <Button size="sm" onClick={() => setEditing("new")}><Plus className="h-4 w-4" /> Add integration</Button>} />
      {isLoading ? <LoadingSpinner /> : !data?.length ? (
        <Card><EmptyState icon={<Plug className="h-8 w-8" />} title="No integrations configured" description="Add Email first so alert notifications and scheduled reports can be delivered." /></Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data.map((i) => (
            <Card key={i.id}>
              <CardHeader>
                <div>
                  <CardTitle>{i.name}</CardTitle>
                  <p className="text-xs text-muted-foreground">{titleCase(i.integration_type)}</p>
                </div>
                <StatusBadge value={i.status} />
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-sm text-muted-foreground">{DESCRIPTIONS[i.integration_type]}</p>
                <div className="flex items-center justify-between text-xs text-muted-foreground">
                  <span>{i.is_enabled ? "Enabled" : "Disabled"}</span>
                  <span>{i.integration_type === "active_directory" ? "Last sync" : "Last success"}: {timeAgo(i.last_sync)}</span>
                </div>
                {result[i.id] && <Alert tone={result[i.id].success ? "info" : "error"}>{result[i.id].message}</Alert>}
                {!result[i.id] && i.error_message && <Alert tone="error">{i.error_message}</Alert>}
                {i.integration_type === "active_directory" && <Link to="/directory" className="block text-sm text-primary hover:underline">View AD computers →</Link>}
                {canWrite && (
                  <div className="flex gap-2">
                    <Button size="sm" variant="outline" loading={test.isPending && test.variables?.id === i.id}
                      onClick={() => test.mutate({ id: i.id }, { onSuccess: (r) => setResult((s) => ({ ...s, [i.id]: r })) })}>
                      <Zap className="h-4 w-4" /> Test
                    </Button>
                    {i.integration_type === "active_directory" && (
                      <Button size="sm" variant="outline" loading={sync.isPending && sync.variables?.id === i.id}
                        onClick={() => sync.mutate({ id: i.id }, { onSuccess: (r) => setResult((s) => ({ ...s, [i.id]: r })) })}>
                        <RefreshCw className="h-4 w-4" /> Sync now
                      </Button>
                    )}
                    <Button size="sm" variant="outline" onClick={() => setEditing(i)}>Configure</Button>
                    <Button size="sm" variant="ghost" className="ml-auto text-red-600" onClick={() => setDeleting(i)} aria-label="Delete"><Trash2 className="h-4 w-4" /></Button>
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
      {editing && types && <IntegrationForm integration={editing} types={types} onClose={() => setEditing(null)} />}
      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} title="Remove integration?" message={`${deleting?.name} and its stored credentials will be deleted.`}
        destructive confirmLabel="Remove" loading={del.isPending} onConfirm={() => del.mutate(undefined)} />
    </div>
  );
}
