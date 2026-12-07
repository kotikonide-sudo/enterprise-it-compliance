import { useState } from "react";
import { Link } from "react-router-dom";
import { Pencil, Plus, Trash2, UserMinus } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Field } from "@/components/ui/label";
import { Tabs } from "@/components/ui/tabs";
import { DataTable } from "@/components/common/DataTable";
import { RemoteTable } from "@/components/common/RemoteTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ComplianceScore } from "@/components/common/ComplianceScore";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { SearchInput } from "@/components/common/SearchFilter";
import { BulkActionBar } from "@/components/common/BulkActionBar";
import { useGet, useSend } from "@/hooks/useApi";
import { useGroups } from "@/hooks/useEndpoints";
import { useDebounce } from "@/hooks/useDebounce";
import { useAuth } from "@/hooks/useAuth";
import { GROUP_TYPES } from "@/lib/constants";
import { timeAgo, titleCase } from "@/lib/utils";
import type { Department, Endpoint, Group } from "@/types";

function GroupForm({ group, onClose }: { group: Group | "new"; onClose: () => void }) {
  const isNew = group === "new";
  const [form, setForm] = useState(isNew ? { name: "", description: "", group_type: "custom" } : { name: group.name, description: group.description ?? "", group_type: group.group_type });
  const save = useSend(isNew ? "post" : "put", isNew ? "/groups" : `/groups/${group.id}`, { invalidate: ["/groups", "/endpoints"], success: "Group saved", onSuccess: onClose });
  return (
    <Dialog open onClose={onClose} title={isNew ? "New group" : `Edit ${form.name}`}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={save.isPending} disabled={!form.name} onClick={() => save.mutate(form)}>Save</Button></>}>
      <div className="space-y-3">
        <Field label="Name *"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="Type" hint="Pilot groups receive policies while they're in testing or pilot.">
          <Select value={form.group_type} onChange={(e) => setForm({ ...form, group_type: e.target.value })} options={GROUP_TYPES.map((t) => ({ value: t, label: titleCase(t) }))} />
        </Field>
        <Field label="Description"><Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
      </div>
    </Dialog>
  );
}

function AddMembers({ group, onClose }: { group: Group; onClose: () => void }) {
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const q = useDebounce(search);
  const add = useSend("post", `/groups/${group.id}/members`, { invalidate: ["/groups", "/endpoints"], onSuccess: onClose });
  return (
    <Dialog open onClose={onClose} size="lg" title={`Add endpoints to ${group.name}`}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={add.isPending} disabled={!selected.size} onClick={() => add.mutate({ endpoint_ids: [...selected] })}>Add {selected.size || ""}</Button></>}>
      <div className="mb-3"><SearchInput value={search} onChange={setSearch} /></div>
      <RemoteTable<Endpoint>
        path="/endpoints"
        params={{ search: q }}
        pageSize={10}
        selectable
        selected={selected}
        onSelectedChange={setSelected}
        columns={[
          { key: "computer_name", header: "Endpoint", className: "font-medium" },
          { key: "department", header: "Department", render: (e) => e.department?.name ?? "—" },
          { key: "status", header: "Status", render: (e) => <StatusBadge value={e.status} /> },
        ]}
      />
    </Dialog>
  );
}

function GroupDetail({ group, canWrite }: { group: Group; canWrite: boolean }) {
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [adding, setAdding] = useState(false);
  const remove = useSend("delete", `/groups/${group.id}/members`, { invalidate: ["/groups", "/endpoints"], onSuccess: () => setSelected(new Set()) });
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{group.name} <StatusBadge value={group.group_type === "pilot" ? "pilot" : undefined} /></CardTitle>
          {group.description && <p className="mt-0.5 text-xs text-muted-foreground">{group.description}</p>}
        </div>
        {canWrite && <Button size="sm" variant="outline" onClick={() => setAdding(true)}><Plus className="h-4 w-4" /> Add endpoints</Button>}
      </CardHeader>
      {canWrite && (
        <BulkActionBar count={selected.size} onClear={() => setSelected(new Set())}>
          <Button size="sm" variant="outline" loading={remove.isPending} onClick={() => remove.mutate({ endpoint_ids: [...selected] })}><UserMinus className="h-4 w-4" /> Remove from group</Button>
        </BulkActionBar>
      )}
      <RemoteTable<Endpoint>
        path={`/groups/${group.id}/members`}
        selectable={canWrite}
        selected={selected}
        onSelectedChange={setSelected}
        empty={<EmptyState title="No members" />}
        columns={[
          { key: "computer_name", header: "Endpoint", render: (e) => <Link to={`/endpoints/${e.id}`} className="font-medium text-primary hover:underline">{e.computer_name}</Link> },
          { key: "status", header: "Status", render: (e) => <StatusBadge value={e.status} /> },
          { key: "compliance_score", header: "Compliance", render: (e) => <ComplianceScore score={e.compliance_score} /> },
          { key: "last_checkin", header: "Last seen", render: (e) => <span className="text-xs">{timeAgo(e.last_checkin)}</span> },
        ]}
      />
      {adding && <AddMembers group={group} onClose={() => setAdding(false)} />}
    </Card>
  );
}

function DepartmentManager({ canWrite }: { canWrite: boolean }) {
  const { data, isLoading } = useGet<Department[]>("/departments");
  const [editing, setEditing] = useState<Department | "new" | null>(null);
  const [form, setForm] = useState({ name: "", description: "", manager_name: "", manager_email: "", parent_id: "" });
  const isNew = editing === "new";
  const save = useSend(isNew ? "post" : "put", isNew ? "/departments" : `/departments/${(editing as Department | null)?.id ?? 0}`, { invalidate: ["/departments", "/compliance"], success: "Department saved", onSuccess: () => setEditing(null) });
  const del = useSend<{ id: number }>("delete", (v) => `/departments/${v.id}`, { invalidate: ["/departments"] });
  const open = (d: Department | "new") => {
    setEditing(d);
    setForm(d === "new" ? { name: "", description: "", manager_name: "", manager_email: "", parent_id: "" } : { name: d.name, description: d.description ?? "", manager_name: d.manager_name ?? "", manager_email: d.manager_email ?? "", parent_id: String(d.parent_id ?? "") });
  };
  const nameOf = (id?: number | null) => data?.find((d) => d.id === id)?.name;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Departments</CardTitle>
        {canWrite && <Button size="sm" variant="outline" onClick={() => open("new")}><Plus className="h-4 w-4" /> New department</Button>}
      </CardHeader>
      <DataTable
        rows={data}
        loading={isLoading}
        empty={<EmptyState title="No departments" />}
        columns={[
          { key: "name", header: "Name", className: "font-medium" },
          { key: "parent", header: "Parent", render: (d) => nameOf(d.parent_id) ?? "—" },
          { key: "manager_name", header: "Manager", render: (d) => d.manager_name ? <span>{d.manager_name} <span className="text-xs text-muted-foreground">{d.manager_email}</span></span> : "—" },
          { key: "endpoint_count", header: "Endpoints", render: (d) => <Link to={`/endpoints?department_id=${d.id}`} className="text-primary hover:underline">{d.endpoint_count}</Link> },
          {
            key: "x", header: "", className: "w-20",
            render: (d) => canWrite && (
              <div className="flex gap-1">
                <button className="rounded p-1 hover:bg-muted" onClick={() => open(d)} aria-label="Edit"><Pencil className="h-4 w-4" /></button>
                <button className="rounded p-1 hover:bg-muted hover:text-red-600" onClick={() => del.mutate({ id: d.id })} aria-label="Deactivate"><Trash2 className="h-4 w-4" /></button>
              </div>
            ),
          },
        ]}
      />
      <Dialog open={editing !== null} onClose={() => setEditing(null)} title={isNew ? "New department" : "Edit department"}
        footer={<><Button variant="outline" onClick={() => setEditing(null)}>Cancel</Button><Button loading={save.isPending} disabled={!form.name}
          onClick={() => save.mutate({ ...form, manager_email: form.manager_email || null, parent_id: form.parent_id ? Number(form.parent_id) : null })}>Save</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Name *"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Parent"><Select value={form.parent_id} onChange={(e) => setForm({ ...form, parent_id: e.target.value })} options={(data ?? []).filter((d) => editing === "new" || d.id !== (editing as Department | null)?.id).map((d) => ({ value: d.id, label: d.name }))} placeholder="None" /></Field>
          <Field label="Manager"><Input value={form.manager_name} onChange={(e) => setForm({ ...form, manager_name: e.target.value })} /></Field>
          <Field label="Manager email"><Input type="email" value={form.manager_email} onChange={(e) => setForm({ ...form, manager_email: e.target.value })} /></Field>
          <Field label="Description" className="sm:col-span-2"><Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
        </div>
      </Dialog>
    </Card>
  );
}

export default function GroupsPage() {
  const { data: groups, isLoading } = useGroups();
  const [tab, setTab] = useState("groups");
  const [active, setActive] = useState<number | null>(null);
  const [form, setForm] = useState<Group | "new" | null>(null);
  const [deleting, setDeleting] = useState<Group | null>(null);
  const { can } = useAuth();
  const canWrite = can("groups", "write");
  const del = useSend("delete", `/groups/${deleting?.id}`, { invalidate: ["/groups"], success: "Group deleted", onSuccess: () => { setDeleting(null); setActive(null); } });
  const activeGroup = groups?.find((g) => g.id === active) ?? groups?.[0];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Groups & Departments"
        description="Groups target policies and deployments; departments drive reporting and USB scoping."
        actions={canWrite && tab === "groups" && <Button size="sm" onClick={() => setForm("new")}><Plus className="h-4 w-4" /> New group</Button>}
      />
      <Tabs tabs={[{ value: "groups", label: "Groups", count: groups?.length }, { value: "departments", label: "Departments" }]} value={tab} onChange={setTab} />
      {tab === "departments" ? <DepartmentManager canWrite={canWrite} /> : (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-1">
            <DataTable
              rows={groups}
              loading={isLoading}
              onRowClick={(g) => setActive(g.id)}
              empty={<EmptyState title="No groups yet" description="Create a pilot group to stage policy rollouts." />}
              columns={[
                { key: "name", header: "Group", render: (g) => <div className={g.id === activeGroup?.id ? "font-semibold text-primary" : "font-medium"}>{g.name}<p className="text-xs font-normal text-muted-foreground">{titleCase(g.group_type)} · {g.member_count} endpoints</p></div> },
                { key: "average_compliance", header: "Avg", render: (g) => `${g.average_compliance.toFixed(0)}%` },
                {
                  key: "x", header: "", className: "w-16",
                  render: (g) => canWrite && (
                    <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
                      <button className="rounded p-1 hover:bg-muted" onClick={() => setForm(g)} aria-label="Edit"><Pencil className="h-4 w-4" /></button>
                      <button className="rounded p-1 hover:bg-muted hover:text-red-600" onClick={() => setDeleting(g)} aria-label="Delete"><Trash2 className="h-4 w-4" /></button>
                    </div>
                  ),
                },
              ]}
            />
          </Card>
          <div className="lg:col-span-2">{activeGroup && <GroupDetail key={activeGroup.id} group={activeGroup} canWrite={canWrite} />}</div>
        </div>
      )}
      {form && <GroupForm group={form} onClose={() => setForm(null)} />}
      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} title="Delete group?" message={`${deleting?.name} will be deleted. Endpoints are not affected. Groups targeted by policies can't be deleted.`}
        destructive confirmLabel="Delete" loading={del.isPending} onConfirm={() => del.mutate(undefined)} />
    </div>
  );
}
