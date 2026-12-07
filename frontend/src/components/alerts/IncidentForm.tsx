import { useState } from "react";
import { Dialog } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Field } from "@/components/ui/label";
import { useGet, useSend } from "@/hooks/useApi";
import { SEVERITIES } from "@/lib/constants";
import { titleCase } from "@/lib/utils";
import type { Endpoint, Paginated } from "@/types";

export function IncidentForm({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [form, setForm] = useState({ title: "", severity: "medium", description: "", endpoint_id: "" });
  const { data: endpoints } = useGet<Paginated<Endpoint>>(open ? "/endpoints" : null, { page_size: 500 });
  const create = useSend("post", "/alerts", {
    invalidate: ["/alerts", "/compliance"],
    success: "Incident created",
    onSuccess: () => { setForm({ title: "", severity: "medium", description: "", endpoint_id: "" }); onClose(); },
  });
  return (
    <Dialog open={open} onClose={onClose} title="New incident" description="Manually raise an alert for tracking and assignment."
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={create.isPending} disabled={!form.title}
        onClick={() => create.mutate({ ...form, endpoint_id: form.endpoint_id ? Number(form.endpoint_id) : null })}>Create</Button></>}>
      <div className="space-y-3">
        <Field label="Title *"><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Severity"><Select value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })} options={SEVERITIES.map((s) => ({ value: s, label: titleCase(s) }))} /></Field>
          <Field label="Endpoint"><Select value={form.endpoint_id} onChange={(e) => setForm({ ...form, endpoint_id: e.target.value })} options={(endpoints?.items ?? []).map((e) => ({ value: e.id, label: e.computer_name }))} placeholder="None" /></Field>
        </div>
        <Field label="Description"><Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
      </div>
    </Dialog>
  );
}
