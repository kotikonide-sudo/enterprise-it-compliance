import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Select } from "@/components/ui/select";
import { Checkbox } from "@/components/ui/checkbox";
import { Field } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/common/DataTable";
import { EmptyState } from "@/components/common/EmptyState";
import { useGet, useSend } from "@/hooks/useApi";
import { useDepartments, useGroups } from "@/hooks/useEndpoints";
import { titleCase } from "@/lib/utils";
import type { Endpoint, Paginated, PolicyDetail } from "@/types";

export function PolicyAssignment({ policy, canWrite }: { policy: PolicyDetail; canWrite: boolean }) {
  const [open, setOpen] = useState(false);
  const [targetType, setTargetType] = useState("group");
  const [targetId, setTargetId] = useState("");
  const [exclusion, setExclusion] = useState(false);
  const { data: groups } = useGroups();
  const { data: departments } = useDepartments();
  const { data: endpoints } = useGet<Paginated<Endpoint>>(open && targetType === "endpoint" ? "/endpoints" : null, { page_size: 500 });

  const add = useSend("post", `/policies/${policy.id}/assignments`, {
    invalidate: ["/policies"],
    success: "Assignment added",
    onSuccess: () => { setOpen(false); setTargetId(""); setExclusion(false); },
  });
  const remove = useSend<{ id: number }>("delete", (v) => `/policies/${policy.id}/assignments/${v.id}`, { invalidate: ["/policies"] });

  const targetOptions =
    targetType === "group" ? (groups ?? []).map((g) => ({ value: g.id, label: `${g.name} (${titleCase(g.group_type)})` }))
    : targetType === "department" ? (departments ?? []).map((d) => ({ value: d.id, label: d.name }))
    : targetType === "endpoint" ? (endpoints?.items ?? []).map((e) => ({ value: e.id, label: e.computer_name }))
    : [];

  return (
    <Card>
      <CardHeader>
        <CardTitle>Targets</CardTitle>
        {canWrite && <Button size="sm" variant="outline" onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> Add target</Button>}
      </CardHeader>
      <DataTable
        rows={policy.assignments}
        empty={<EmptyState title="No targets" description="Assign this policy to all endpoints, a group, a department or individual endpoints." />}
        columns={[
          { key: "target_type", header: "Type", render: (a) => titleCase(a.target_type) },
          { key: "target_name", header: "Target", render: (a) => <span className="font-medium">{a.target_name ?? `#${a.target_id}`}</span> },
          { key: "is_exclusion", header: "Rule", render: (a) => a.is_exclusion ? <Badge tone="red">Exclude</Badge> : <Badge tone="green">Include</Badge> },
          {
            key: "x", header: "", className: "w-10",
            render: (a) => canWrite && (
              <button className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-red-600" onClick={() => remove.mutate({ id: a.id })} aria-label="Remove assignment">
                <Trash2 className="h-4 w-4" />
              </button>
            ),
          },
        ]}
      />
      <p className="border-t px-4 py-2 text-xs text-muted-foreground">
        While a policy is in <b>testing</b> or <b>pilot</b>, it only reaches pilot groups and individually assigned endpoints. Exclusions always win.
      </p>
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        title="Add target"
        footer={
          <>
            <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button
              loading={add.isPending}
              disabled={targetType !== "all" && !targetId}
              onClick={() => add.mutate({ target_type: targetType, target_id: targetType === "all" ? null : Number(targetId), is_exclusion: exclusion })}
            >
              Add
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <Field label="Target type">
            <Select value={targetType} onChange={(e) => { setTargetType(e.target.value); setTargetId(""); }}
              options={[{ value: "all", label: "All endpoints" }, { value: "group", label: "Group" }, { value: "department", label: "Department" }, { value: "endpoint", label: "Single endpoint" }]} />
          </Field>
          {targetType !== "all" && (
            <Field label={titleCase(targetType)}>
              <Select value={targetId} onChange={(e) => setTargetId(e.target.value)} options={targetOptions} placeholder="Select…" />
            </Field>
          )}
          <Checkbox label="Exclude these endpoints instead of including them" checked={exclusion} onChange={(e) => setExclusion(e.target.checked)} />
        </div>
      </Dialog>
    </Card>
  );
}
