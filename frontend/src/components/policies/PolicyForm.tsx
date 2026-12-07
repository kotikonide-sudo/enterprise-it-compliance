import { useEffect, useState } from "react";
import { Dialog } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Field } from "@/components/ui/label";
import { useSend } from "@/hooks/useApi";
import { usePolicyTemplates } from "@/hooks/usePolicies";
import { CATEGORY_LABELS, ENFORCEMENT_MODES, POLICY_CATEGORIES } from "@/lib/constants";
import { titleCase } from "@/lib/utils";
import type { Policy } from "@/types";

/** Renders an editor for a flat settings object: booleans → switch, numbers → number input, strings → text. */
export function SettingsEditor({ value, onChange }: { value: Record<string, unknown>; onChange: (v: Record<string, unknown>) => void }) {
  const entries = Object.entries(value);
  if (!entries.length) return <p className="text-sm text-muted-foreground">No settings for this category.</p>;
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {entries.map(([k, v]) => {
        const label = titleCase(k);
        if (typeof v === "boolean") return <div key={k} className="flex items-end pb-1"><Switch checked={v} onChange={(b) => onChange({ ...value, [k]: b })} label={label} /></div>;
        if (typeof v === "number") return <Field key={k} label={label}><Input type="number" value={v} onChange={(e) => onChange({ ...value, [k]: Number(e.target.value) })} /></Field>;
        if (k === "script") return <Field key={k} label={label} className="sm:col-span-2" hint="PowerShell; must print the expected output when compliant."><Textarea className="font-mono text-xs" value={String(v ?? "")} onChange={(e) => onChange({ ...value, [k]: e.target.value })} /></Field>;
        if (k === "storage_access") return <Field key={k} label={label}><Select value={String(v)} onChange={(e) => onChange({ ...value, [k]: e.target.value })} options={["block", "read_only", "allow"].map((x) => ({ value: x, label: titleCase(x) }))} /></Field>;
        return <Field key={k} label={label}><Input value={String(v ?? "")} onChange={(e) => onChange({ ...value, [k]: e.target.value })} /></Field>;
      })}
    </div>
  );
}

const EMPTY = { name: "", category: "usb", description: "", priority: 100, enforcement_mode: "monitor", is_enabled: true };

export function PolicyForm({ open, onClose, policy, onCreated }: { open: boolean; onClose: () => void; policy?: Policy; onCreated?: (p: Policy) => void }) {
  const { data: templates } = usePolicyTemplates();
  const [form, setForm] = useState(EMPTY);
  const [settings, setSettings] = useState<Record<string, unknown>>({});
  const editing = !!policy;

  useEffect(() => {
    if (!open) return;
    if (policy) {
      setForm({ name: policy.name, category: policy.category, description: policy.description ?? "", priority: policy.priority, enforcement_mode: policy.enforcement_mode, is_enabled: policy.is_enabled });
      setSettings(policy.settings ?? {});
    } else {
      setForm(EMPTY);
      setSettings(templates?.usb ?? {});
    }
  }, [open, policy, templates]);

  const create = useSend<unknown, Policy>("post", "/policies", { invalidate: ["/policies"], success: "Policy created", onSuccess: (p) => { onClose(); onCreated?.(p); } });
  const update = useSend("put", `/policies/${policy?.id}`, { invalidate: ["/policies"], success: "Policy updated", onSuccess: onClose });

  const submit = () => {
    const body = { ...form, priority: Number(form.priority), settings };
    if (editing) {
      const { category: _c, ...rest } = body;
      update.mutate(rest);
    } else create.mutate(body);
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      size="lg"
      title={editing ? `Edit ${policy?.name}` : "New policy"}
      description={editing ? "Changing settings or mode bumps the version and pushes it to targeted endpoints." : "New policies start as drafts. Assign targets, then deploy."}
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} loading={create.isPending || update.isPending} disabled={!form.name}>Save</Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Name *" className="sm:col-span-2"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Category">
            <Select
              value={form.category}
              disabled={editing}
              onChange={(e) => { setForm({ ...form, category: e.target.value }); setSettings(templates?.[e.target.value] ?? {}); }}
              options={POLICY_CATEGORIES.map((c) => ({ value: c, label: CATEGORY_LABELS[c] }))}
            />
          </Field>
          <Field label="Enforcement mode" hint="Monitor: report only · Enforce: agent remediates · Audit: log, no alerts">
            <Select value={form.enforcement_mode} onChange={(e) => setForm({ ...form, enforcement_mode: e.target.value })} options={ENFORCEMENT_MODES.map((m) => ({ value: m, label: titleCase(m) }))} />
          </Field>
          <Field label="Priority" hint="Lower runs first (1–1000)"><Input type="number" min={1} max={1000} value={form.priority} onChange={(e) => setForm({ ...form, priority: Number(e.target.value) })} /></Field>
          <div className="flex items-end pb-1"><Switch checked={form.is_enabled} onChange={(v) => setForm({ ...form, is_enabled: v })} label="Enabled" /></div>
          <Field label="Description" className="sm:col-span-2"><Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
        </div>
        <div className="rounded-md border p-3">
          <p className="mb-3 text-sm font-semibold">{CATEGORY_LABELS[form.category]} settings</p>
          <SettingsEditor value={settings} onChange={setSettings} />
        </div>
      </div>
    </Dialog>
  );
}
