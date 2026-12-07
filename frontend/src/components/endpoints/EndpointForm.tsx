import { useEffect, useState } from "react";
import { Dialog } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/label";
import { useSend } from "@/hooks/useApi";
import { useDepartments } from "@/hooks/useEndpoints";
import { ENDPOINT_STATUSES } from "@/lib/constants";
import { titleCase } from "@/lib/utils";
import type { Endpoint } from "@/types";

const EMPTY = { computer_name: "", asset_tag: "", serial_number: "", manufacturer: "", model: "", operating_system: "", ip_address: "", mac_address: "", department_id: "", location: "", status: "" };

export function EndpointForm({ open, onClose, endpoint }: { open: boolean; onClose: () => void; endpoint?: Endpoint }) {
  const [form, setForm] = useState(EMPTY);
  const { data: departments } = useDepartments();
  const editing = !!endpoint;

  useEffect(() => {
    if (!open) return;
    setForm(endpoint ? Object.fromEntries(Object.keys(EMPTY).map((k) => [k, String((endpoint as any)[k] ?? "")])) as typeof EMPTY : EMPTY);
  }, [open, endpoint]);

  const save = useSend("post", "/endpoints", { invalidate: ["/endpoints"], success: "Endpoint created", onSuccess: onClose });
  const update = useSend("put", `/endpoints/${endpoint?.id}`, { invalidate: ["/endpoints"], success: "Endpoint updated", onSuccess: onClose });

  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const submit = () => {
    const body: Record<string, unknown> = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ""));
    if (body.department_id) body.department_id = Number(body.department_id);
    if (editing) {
      const { computer_name, asset_tag, department_id, location, status } = body;
      update.mutate({ computer_name, asset_tag, department_id: department_id ?? null, location, status });
    } else {
      delete body.status;
      save.mutate(body);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={editing ? `Edit ${endpoint?.computer_name}` : "Add endpoint"}
      description={editing ? "Hardware details are reported by the agent and can't be edited here." : "Pre-register an endpoint. The agent fills in the rest on first check-in."}
      size="lg"
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} loading={save.isPending || update.isPending} disabled={!form.computer_name}>Save</Button>
        </>
      }
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Computer name *"><Input value={form.computer_name} onChange={set("computer_name")} /></Field>
        <Field label="Asset tag"><Input value={form.asset_tag} onChange={set("asset_tag")} /></Field>
        <Field label="Department">
          <Select value={form.department_id} onChange={set("department_id")} options={(departments ?? []).map((d) => ({ value: d.id, label: d.name }))} placeholder="Unassigned" />
        </Field>
        <Field label="Location"><Input value={form.location} onChange={set("location")} /></Field>
        {editing ? (
          <Field label="Status">
            <Select value={form.status} onChange={set("status")} options={ENDPOINT_STATUSES.filter((s) => s !== "decommissioned").map((s) => ({ value: s, label: titleCase(s) }))} />
          </Field>
        ) : (
          <>
            <Field label="Serial number"><Input value={form.serial_number} onChange={set("serial_number")} /></Field>
            <Field label="Manufacturer"><Input value={form.manufacturer} onChange={set("manufacturer")} /></Field>
            <Field label="Model"><Input value={form.model} onChange={set("model")} /></Field>
            <Field label="Operating system"><Input value={form.operating_system} onChange={set("operating_system")} /></Field>
            <Field label="IP address"><Input value={form.ip_address} onChange={set("ip_address")} /></Field>
            <Field label="MAC address"><Input value={form.mac_address} onChange={set("mac_address")} placeholder="00:1A:2B:3C:4D:5E" /></Field>
          </>
        )}
      </div>
    </Dialog>
  );
}
