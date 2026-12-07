import { useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Field } from "@/components/ui/label";
import { DataTable } from "@/components/common/DataTable";
import { BoolBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { useGet, useSend } from "@/hooks/useApi";
import { useGroups } from "@/hooks/useEndpoints";
import { DAYS } from "@/lib/constants";
import type { MaintenanceWindow } from "@/types";

const EMPTY = { name: "", description: "", target_group_id: "", day_of_week: "", start_time: "22:00", end_time: "04:00", allow_reboot: false, is_enabled: true };

export function MaintenanceWindows({ canWrite }: { canWrite: boolean }) {
  const { data, isLoading } = useGet<MaintenanceWindow[]>("/updates/maintenance-windows");
  const { data: groups } = useGroups();
  const [editing, setEditing] = useState<MaintenanceWindow | null | "new">(null);
  const [form, setForm] = useState(EMPTY);
  const groupName = (id?: number | null) => (id ? groups?.find((g) => g.id === id)?.name ?? `#${id}` : "All endpoints");

  const close = () => setEditing(null);
  const create = useSend("post", "/updates/maintenance-windows", { invalidate: ["/updates", "/endpoints"], success: "Window created", onSuccess: close });
  const update = useSend("put", `/updates/maintenance-windows/${editing && editing !== "new" ? editing.id : 0}`, { invalidate: ["/updates", "/endpoints"], success: "Window updated", onSuccess: close });
  const remove = useSend<{ id: number }>("delete", (v) => `/updates/maintenance-windows/${v.id}`, { invalidate: ["/updates"] });

  const open = (w: MaintenanceWindow | "new") => {
    setEditing(w);
    setForm(w === "new" ? EMPTY : {
      name: w.name, description: w.description ?? "", target_group_id: String(w.target_group_id ?? ""), day_of_week: w.day_of_week === null || w.day_of_week === undefined ? "" : String(w.day_of_week),
      start_time: w.start_time.slice(0, 5), end_time: w.end_time.slice(0, 5), allow_reboot: w.allow_reboot, is_enabled: w.is_enabled,
    });
  };
  const submit = () => {
    const body = { ...form, target_group_id: form.target_group_id ? Number(form.target_group_id) : null, day_of_week: form.day_of_week === "" ? null : Number(form.day_of_week) };
    editing === "new" ? create.mutate(body) : update.mutate(body);
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Maintenance windows</CardTitle>
        {canWrite && <Button size="sm" variant="outline" onClick={() => open("new")}><Plus className="h-4 w-4" /> New window</Button>}
      </CardHeader>
      <DataTable
        rows={data}
        loading={isLoading}
        empty={<EmptyState title="No maintenance windows" description="Without a window, agents install approved updates immediately and never reboot automatically." />}
        columns={[
          { key: "name", header: "Name", className: "font-medium" },
          { key: "target", header: "Applies to", render: (w) => groupName(w.target_group_id) },
          { key: "day", header: "Day", render: (w) => (w.day_of_week === null || w.day_of_week === undefined ? "Every day" : DAYS[w.day_of_week]) },
          { key: "time", header: "Time (endpoint local)", render: (w) => `${w.start_time.slice(0, 5)} – ${w.end_time.slice(0, 5)}` },
          { key: "allow_reboot", header: "Reboot", render: (w) => <BoolBadge value={w.allow_reboot} yes="Allowed" no="No" /> },
          { key: "is_enabled", header: "Enabled", render: (w) => <BoolBadge value={w.is_enabled} /> },
          {
            key: "x", header: "", className: "w-20",
            render: (w) => canWrite && (
              <div className="flex gap-1">
                <button className="rounded p-1 hover:bg-muted" onClick={() => open(w)} aria-label="Edit"><Pencil className="h-4 w-4" /></button>
                <button className="rounded p-1 hover:bg-muted hover:text-red-600" onClick={() => remove.mutate({ id: w.id })} aria-label="Delete"><Trash2 className="h-4 w-4" /></button>
              </div>
            ),
          },
        ]}
      />
      <Dialog
        open={editing !== null}
        onClose={close}
        title={editing === "new" ? "New maintenance window" : "Edit maintenance window"}
        footer={<><Button variant="outline" onClick={close}>Cancel</Button><Button onClick={submit} loading={create.isPending || update.isPending} disabled={!form.name}>Save</Button></>}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Name *" className="sm:col-span-2"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Applies to"><Select value={form.target_group_id} onChange={(e) => setForm({ ...form, target_group_id: e.target.value })} options={(groups ?? []).map((g) => ({ value: g.id, label: g.name }))} placeholder="All endpoints" /></Field>
          <Field label="Day"><Select value={form.day_of_week} onChange={(e) => setForm({ ...form, day_of_week: e.target.value })} options={DAYS.map((d, i) => ({ value: i, label: d }))} placeholder="Every day" /></Field>
          <Field label="Start"><Input type="time" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} /></Field>
          <Field label="End" hint="An end before the start spans midnight."><Input type="time" value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} /></Field>
          <Switch checked={form.allow_reboot} onChange={(v) => setForm({ ...form, allow_reboot: v })} label="Allow automatic reboot" />
          <Switch checked={form.is_enabled} onChange={(v) => setForm({ ...form, is_enabled: v })} label="Enabled" />
        </div>
      </Dialog>
    </Card>
  );
}
