import { useState } from "react";
import { KeyRound, Lock, Plus, Unlock } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Field } from "@/components/ui/label";
import { Tabs } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/common/DataTable";
import { FilterBar, FilterSelect, SearchInput } from "@/components/common/SearchFilter";
import { PermissionMatrix } from "@/components/users/PermissionMatrix";
import { useGet, useSend } from "@/hooks/useApi";
import { useListParams } from "@/hooks/useListParams";
import { useAuth } from "@/hooks/useAuth";
import { parseDate, timeAgo, titleCase } from "@/lib/utils";
import type { Paginated, Permissions, Role, User } from "@/types";

function UserForm({ user, roles, onClose }: { user: User | "new"; roles: Role[]; onClose: () => void }) {
  const isNew = user === "new";
  const [form, setForm] = useState(isNew
    ? { username: "", email: "", full_name: "", role_id: String(roles.find((r) => r.name === "readonly")?.id ?? roles[0]?.id ?? ""), password: "", is_active: true }
    : { username: user.username, email: user.email, full_name: user.full_name, role_id: String(user.role_id), password: "", is_active: user.is_active });
  const save = useSend(isNew ? "post" : "put", isNew ? "/users" : `/users/${user.id}`, { invalidate: ["/users"], success: isNew ? "User created" : "User updated", onSuccess: onClose });
  const submit = () => {
    const base = { email: form.email, full_name: form.full_name, role_id: Number(form.role_id) };
    save.mutate(isNew ? { ...base, username: form.username, password: form.password } : { ...base, is_active: form.is_active });
  };
  return (
    <Dialog open onClose={onClose} title={isNew ? "New user" : `Edit ${user.username}`}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={save.isPending} onClick={submit}>Save</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Username"><Input value={form.username} disabled={!isNew} onChange={(e) => setForm({ ...form, username: e.target.value })} /></Field>
        <Field label="Full name"><Input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></Field>
        <Field label="Email" className="sm:col-span-2"><Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
        <Field label="Role"><Select value={form.role_id} onChange={(e) => setForm({ ...form, role_id: e.target.value })} options={roles.map((r) => ({ value: r.id, label: titleCase(r.name) }))} /></Field>
        {isNew ? (
          <Field label="Initial password" hint="12+ chars, upper, lower, digit, symbol"><Input type="password" autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
        ) : (
          <div className="flex items-end pb-1"><Switch checked={form.is_active} onChange={(v) => setForm({ ...form, is_active: v })} label="Active" /></div>
        )}
      </div>
    </Dialog>
  );
}

function ResetPassword({ user, onClose }: { user: User; onClose: () => void }) {
  const [pw, setPw] = useState("");
  const reset = useSend("post", `/users/${user.id}/reset-password`, { onSuccess: onClose });
  return (
    <Dialog open onClose={onClose} title={`Reset password for ${user.username}`} description="Also clears any lockout."
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={reset.isPending} disabled={!pw} onClick={() => reset.mutate({ new_password: pw })}>Reset</Button></>}>
      <Field label="New password" hint="12+ chars, upper, lower, digit, symbol"><Input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
    </Dialog>
  );
}

function RoleManager({ roles, canWrite }: { roles: Role[]; canWrite: boolean }) {
  const { data: resources } = useGet<string[]>("/roles/resources", undefined, { staleTime: Infinity });
  const [activeId, setActiveId] = useState<number | null>(null);
  const role = roles.find((r) => r.id === activeId) ?? roles[0];
  const [draft, setDraft] = useState<Permissions | null>(null);
  const [newRole, setNewRole] = useState<{ name: string; description: string } | null>(null);
  const save = useSend("put", `/roles/${role?.id}`, { invalidate: ["/roles"], success: "Role updated", onSuccess: () => setDraft(null) });
  const create = useSend<unknown, Role>("post", "/roles", { invalidate: ["/roles"], success: "Role created", onSuccess: (r) => { setNewRole(null); setActiveId(r.id); } });
  const del = useSend("delete", `/roles/${role?.id}`, { invalidate: ["/roles"], success: "Role deleted", onSuccess: () => setActiveId(null) });
  const perms = draft ?? role?.permissions ?? {};
  const locked = !canWrite || role?.name === "super_admin";

  return (
    <div className="grid gap-4 lg:grid-cols-4">
      <Card>
        <CardHeader><CardTitle>Roles</CardTitle>{canWrite && <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => setNewRole({ name: "", description: "" })} aria-label="New role"><Plus className="h-4 w-4" /></Button>}</CardHeader>
        <ul className="divide-y">
          {roles.map((r) => (
            <li key={r.id}>
              <button className={`w-full px-4 py-2.5 text-left text-sm hover:bg-muted/50 ${r.id === role?.id ? "bg-muted font-semibold" : ""}`} onClick={() => { setActiveId(r.id); setDraft(null); }}>
                {titleCase(r.name)} {r.is_system_role && <Badge tone="gray" className="ml-1">System</Badge>}
                <p className="text-xs font-normal text-muted-foreground">{r.description}</p>
              </button>
            </li>
          ))}
        </ul>
      </Card>
      {role && (
        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle>{titleCase(role.name)} permissions</CardTitle>
            {!locked && (
              <div className="flex gap-2">
                {!role.is_system_role && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => del.mutate(undefined)}>Delete role</Button>}
                <Button size="sm" disabled={!draft} loading={save.isPending} onClick={() => save.mutate({ permissions: draft })}>Save changes</Button>
              </div>
            )}
          </CardHeader>
          <CardContent><PermissionMatrix resources={resources ?? []} value={perms} onChange={setDraft} readOnly={locked} /></CardContent>
        </Card>
      )}
      <Dialog open={!!newRole} onClose={() => setNewRole(null)} title="New role" description="Starts with no access; set permissions after creating it."
        footer={<><Button variant="outline" onClick={() => setNewRole(null)}>Cancel</Button><Button loading={create.isPending} disabled={!newRole?.name} onClick={() => create.mutate({ ...newRole, permissions: {} })}>Create</Button></>}>
        {newRole && (
          <div className="space-y-3">
            <Field label="Name" hint="lowercase_with_underscores"><Input value={newRole.name} onChange={(e) => setNewRole({ ...newRole, name: e.target.value.toLowerCase().replace(/\s+/g, "_") })} /></Field>
            <Field label="Description"><Input value={newRole.description} onChange={(e) => setNewRole({ ...newRole, description: e.target.value })} /></Field>
          </div>
        )}
      </Dialog>
    </div>
  );
}

export default function UsersPage() {
  const list = useListParams(["role_id", "is_active", "tab"]);
  const tab = list.filters.tab || "users";
  const { tab: _t, ...params } = list.apiParams as Record<string, unknown>;
  const { data, isLoading } = useGet<Paginated<User>>("/users", params);
  const { data: roles } = useGet<Role[]>("/roles");
  const { can, user: me } = useAuth();
  const canWrite = can("users", "write");
  const [editing, setEditing] = useState<User | "new" | null>(null);
  const [resetting, setResetting] = useState<User | null>(null);
  const unlock = useSend<{ id: number }>("post", (v) => `/users/${v.id}/unlock`, { invalidate: ["/users"] });
  const isLocked = (u: User) => !!u.locked_until && (parseDate(u.locked_until)?.getTime() ?? 0) > Date.now();

  return (
    <div className="space-y-4">
      <PageHeader title="Users & Roles" description="Console accounts and what each role is allowed to see and change."
        actions={canWrite && tab === "users" && <Button size="sm" onClick={() => setEditing("new")}><Plus className="h-4 w-4" /> New user</Button>} />
      <Tabs tabs={[{ value: "users", label: "Users", count: data?.total }, { value: "roles", label: "Roles & permissions" }]} value={tab} onChange={(v) => list.set("tab", v === "users" ? "" : v)} />
      {tab === "roles" ? <RoleManager roles={roles ?? []} canWrite={canWrite} /> : (
        <Card>
          <FilterBar>
            <SearchInput value={list.search} onChange={list.setSearch} placeholder="Name, username, email…" />
            <FilterSelect value={list.filters.role_id} onChange={(v) => list.setFilter("role_id", v)} options={(roles ?? []).map((r) => ({ value: r.id, label: titleCase(r.name) }))} placeholder="All roles" />
            <FilterSelect value={list.filters.is_active} onChange={(v) => list.setFilter("is_active", v)} options={[{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }]} placeholder="Any status" />
          </FilterBar>
          <DataTable
            rows={data?.items}
            loading={isLoading}
            page={data?.page}
            pages={data?.pages}
            total={data?.total}
            onPageChange={list.setPage}
            onRowClick={canWrite ? setEditing : undefined}
            columns={[
              { key: "full_name", header: "Name", render: (u) => <div><p className="font-medium">{u.full_name} {u.id === me?.id && <Badge tone="blue">You</Badge>}</p><p className="text-xs text-muted-foreground">{u.username} · {u.email}</p></div> },
              { key: "role", header: "Role", render: (u) => titleCase(u.role?.name) },
              { key: "status", header: "Status", render: (u) => !u.is_active ? <Badge tone="gray">Inactive</Badge> : isLocked(u) ? <Badge tone="red"><Lock className="h-3 w-3" /> Locked</Badge> : <Badge tone="green">Active</Badge> },
              { key: "mfa_enabled", header: "MFA", render: (u) => u.mfa_enabled ? <Badge tone="green">On</Badge> : <Badge tone="gray">Off</Badge> },
              { key: "last_login", header: "Last sign-in", render: (u) => <span className="text-xs">{timeAgo(u.last_login)}</span> },
              {
                key: "x", header: "",
                render: (u) => canWrite && (
                  <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
                    {isLocked(u) && <button className="rounded p-1 hover:bg-muted" title="Unlock" onClick={() => unlock.mutate({ id: u.id })}><Unlock className="h-4 w-4" /></button>}
                    <button className="rounded p-1 hover:bg-muted" title="Reset password" onClick={() => setResetting(u)}><KeyRound className="h-4 w-4" /></button>
                  </div>
                ),
              },
            ]}
          />
        </Card>
      )}
      {editing && roles && <UserForm user={editing} roles={roles} onClose={() => setEditing(null)} />}
      {resetting && <ResetPassword user={resetting} onClose={() => setResetting(null)} />}
    </div>
  );
}
