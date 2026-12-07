import { useState } from "react";
import { Link } from "react-router-dom";
import { Check, Plus, Trash2, X } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/label";
import { Tabs } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { DataTable } from "@/components/common/DataTable";
import { RemoteTable } from "@/components/common/RemoteTable";
import { BoolBadge, StatusBadge } from "@/components/common/StatusBadge";
import { FilterBar, FilterSelect, SearchInput } from "@/components/common/SearchFilter";
import { ExportButton } from "@/components/common/ExportButton";
import { EmptyState } from "@/components/common/EmptyState";
import { useGet, useSend } from "@/hooks/useApi";
import { useDebounce } from "@/hooks/useDebounce";
import { useAuth } from "@/hooks/useAuth";
import { useDepartments } from "@/hooks/useEndpoints";
import { formatDate, titleCase } from "@/lib/utils";
import type { USBEvent } from "@/types";

interface Overview { events_24h: number; blocked_24h: number; unauthorized_24h: number; unique_devices_7d: number; allowlisted_devices: number; top_endpoints: { endpoint_id: number; computer_name: string; unauthorized_events: number }[]; by_device_type: Record<string, number> }
interface AllowEntry { id: number; device_id?: string; vendor_id?: string; product_id?: string; serial_number?: string; description?: string; allowed_departments: number[]; access_level: string; expires_at?: string; is_active: boolean; created_at?: string }

const EMPTY = { description: "", vendor_id: "", product_id: "", serial_number: "", device_id: "", access_level: "full", allowed_departments: "", expires_at: "" };

function AllowlistDialog({ open, onClose, fromEvent }: { open: boolean; onClose: () => void; fromEvent?: USBEvent | null }) {
  const { data: departments } = useDepartments();
  const [form, setForm] = useState(EMPTY);
  const [lastOpen, setLastOpen] = useState(false);
  if (open && !lastOpen) {
    setLastOpen(true);
    setForm(fromEvent ? { ...EMPTY, description: fromEvent.device_name ?? "", vendor_id: fromEvent.vendor_id ?? "", product_id: fromEvent.product_id ?? "", serial_number: fromEvent.serial_number ?? "" } : EMPTY);
  }
  if (!open && lastOpen) setLastOpen(false);
  const add = useSend("post", "/usb/allowlist", { invalidate: ["/usb"], success: "Device allowlisted", onSuccess: onClose });
  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Allow USB device"
      description="Match by serial number (one physical device), or by vendor + product ID (a whole model)."
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={add.isPending} onClick={() => add.mutate({
        ...Object.fromEntries(Object.entries(form).filter(([, v]) => v !== "")),
        allowed_departments: form.allowed_departments ? [Number(form.allowed_departments)] : [],
        expires_at: form.expires_at ? `${form.expires_at}T23:59:59` : null,
      })}>Allow</Button></>}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Description" className="sm:col-span-2"><Input value={form.description} onChange={set("description")} placeholder="e.g. Finance team encrypted drives" /></Field>
        <Field label="Vendor ID (VID)"><Input value={form.vendor_id} onChange={set("vendor_id")} placeholder="0781" className="font-mono" /></Field>
        <Field label="Product ID (PID)"><Input value={form.product_id} onChange={set("product_id")} placeholder="5581" className="font-mono" /></Field>
        <Field label="Serial number" className="sm:col-span-2"><Input value={form.serial_number} onChange={set("serial_number")} className="font-mono" /></Field>
        <Field label="Access"><Select value={form.access_level} onChange={set("access_level")} options={[{ value: "full", label: "Read/write" }, { value: "read_only", label: "Read-only" }, { value: "blocked", label: "Always block" }]} /></Field>
        <Field label="Department"><Select value={form.allowed_departments} onChange={set("allowed_departments")} options={(departments ?? []).map((d) => ({ value: d.id, label: d.name }))} placeholder="All departments" /></Field>
        <Field label="Expires"><Input type="date" value={form.expires_at} onChange={set("expires_at")} /></Field>
      </div>
    </Dialog>
  );
}

export default function USBManagementPage() {
  const { data: o, isLoading } = useGet<Overview>("/usb/overview");
  const [tab, setTab] = useState("events");
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("");
  const [auth, setAuth] = useState("");
  const q = useDebounce(search);
  const { can } = useAuth();
  const canWrite = can("usb", "write");
  const { data: allowlist, isLoading: alLoading } = useGet<AllowEntry[]>(tab === "allowlist" ? "/usb/allowlist" : null);
  const { data: pending, isLoading: pLoading } = useGet<AllowEntry[]>("/usb/exceptions");
  const { data: departments } = useDepartments();
  const [allowOpen, setAllowOpen] = useState(false);
  const [fromEvent, setFromEvent] = useState<USBEvent | null>(null);
  const remove = useSend<{ id: number }>("delete", (v) => `/usb/allowlist/${v.id}`, { invalidate: ["/usb"] });
  const decide = useSend<{ id: number; approve: boolean }>("post", (v) => `/usb/exceptions/${v.id}/decision`, { invalidate: ["/usb"], success: "Decision recorded" });
  const depName = (ids: number[]) => ids?.length ? ids.map((i) => departments?.find((d) => d.id === i)?.name ?? `#${i}`).join(", ") : "All";

  return (
    <div className="space-y-5">
      <PageHeader
        title="USB Device Control"
        description="Removable storage activity, blocks, and the device allowlist."
        actions={canWrite && <Button size="sm" onClick={() => { setFromEvent(null); setAllowOpen(true); }}><Plus className="h-4 w-4" /> Allow device</Button>}
      />
      <StatGrid>
        <StatCard label="Events (24h)" value={o?.events_24h ?? 0} loading={isLoading} />
        <StatCard label="Blocked (24h)" value={o?.blocked_24h ?? 0} accent={o?.blocked_24h ? "amber" : "default"} loading={isLoading} />
        <StatCard label="Unauthorized (24h)" value={o?.unauthorized_24h ?? 0} accent={o?.unauthorized_24h ? "red" : "green"} loading={isLoading} />
        <StatCard label="Unique devices (7d)" value={o?.unique_devices_7d ?? 0} loading={isLoading} />
        <StatCard label="Allowlisted" value={o?.allowlisted_devices ?? 0} loading={isLoading} />
        <StatCard label="Pending requests" value={pending?.length ?? 0} accent={pending?.length ? "amber" : "default"} loading={pLoading} />
      </StatGrid>
      {!!o?.top_endpoints.length && (
        <Card>
          <CardHeader><CardTitle>Most unauthorized activity (7 days)</CardTitle></CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {o.top_endpoints.map((t) => (
              <Link key={t.endpoint_id} to={`/endpoints/${t.endpoint_id}?tab=events`}>
                <Badge tone="red" className="text-sm">{t.computer_name} · {t.unauthorized_events}</Badge>
              </Link>
            ))}
          </CardContent>
        </Card>
      )}
      <Tabs tabs={[{ value: "events", label: "Events" }, { value: "allowlist", label: "Allowlist" }, { value: "requests", label: "Exception requests", count: pending?.length }]} value={tab} onChange={setTab} />
      <Card>
        {tab === "events" && (
          <>
            <FilterBar actions={<ExportButton path="/usb/events/export" params={{ days: 30, only_unauthorized: auth === "false" }} />}>
              <SearchInput value={search} onChange={setSearch} placeholder="Device, serial, user, computer…" />
              <FilterSelect value={action} onChange={setAction} options={["connected", "blocked", "allowed", "disconnected"].map((a) => ({ value: a, label: titleCase(a) }))} placeholder="Any action" />
              <FilterSelect value={auth} onChange={setAuth} options={[{ value: "false", label: "Unauthorized" }, { value: "true", label: "Authorized" }]} placeholder="Any authorization" />
            </FilterBar>
            <RemoteTable<USBEvent>
              path="/usb/events"
              params={{ search: q, action, is_authorized: auth }}
              columns={[
                { key: "event_time", header: "Time", render: (e) => <span className="text-xs">{formatDate(e.event_time)}</span> },
                { key: "computer_name", header: "Endpoint", render: (e) => <Link to={`/endpoints/${e.endpoint_id}?tab=events`} className="font-medium text-primary hover:underline">{e.computer_name}</Link> },
                { key: "user_name", header: "User", className: "text-xs" },
                { key: "device_name", header: "Device", render: (e) => <div><p>{e.device_name ?? "Unknown"}</p><p className="text-xs text-muted-foreground">{e.manufacturer}</p></div> },
                { key: "vid", header: "VID:PID", render: (e) => <span className="font-mono text-xs">{e.vendor_id}:{e.product_id}</span> },
                { key: "serial_number", header: "Serial", className: "font-mono text-xs" },
                { key: "action", header: "Action", render: (e) => <StatusBadge value={e.action} /> },
                { key: "is_authorized", header: "Authorized", render: (e) => <BoolBadge value={e.is_authorized} /> },
                {
                  key: "x", header: "",
                  render: (e) => canWrite && !e.is_authorized && e.device_type === "storage" && (
                    <Button size="sm" variant="ghost" onClick={() => { setFromEvent(e); setAllowOpen(true); }}>Allow</Button>
                  ),
                },
              ]}
            />
          </>
        )}
        {tab === "allowlist" && (
          <DataTable
            rows={allowlist}
            loading={alLoading}
            empty={<EmptyState title="No allowlisted devices" description="All removable storage is subject to the USB policy." />}
            columns={[
              { key: "description", header: "Description", className: "font-medium" },
              { key: "ids", header: "VID:PID", render: (a) => a.vendor_id ? <span className="font-mono text-xs">{a.vendor_id}:{a.product_id ?? "*"}</span> : "—" },
              { key: "serial_number", header: "Serial", className: "font-mono text-xs" },
              { key: "access_level", header: "Access", render: (a) => <Badge tone={a.access_level === "full" ? "green" : a.access_level === "read_only" ? "blue" : "red"}>{titleCase(a.access_level)}</Badge> },
              { key: "departments", header: "Departments", render: (a) => depName(a.allowed_departments) },
              { key: "expires_at", header: "Expires", render: (a) => <span className="text-xs">{a.expires_at ? formatDate(a.expires_at, "yyyy-MM-dd") : "Never"}</span> },
              { key: "x", header: "", render: (a) => canWrite && <button className="rounded p-1 hover:bg-muted hover:text-red-600" onClick={() => remove.mutate({ id: a.id })} aria-label="Remove"><Trash2 className="h-4 w-4" /></button> },
            ]}
          />
        )}
        {tab === "requests" && (
          <DataTable
            rows={pending}
            loading={pLoading}
            empty={<EmptyState title="No pending requests" />}
            columns={[
              { key: "description", header: "Request", render: (a) => a.description?.replace(/^\[PENDING[^\]]*\]\s*/, "") },
              { key: "ids", header: "Device", render: (a) => <span className="font-mono text-xs">{a.vendor_id}:{a.product_id} {a.serial_number}</span> },
              { key: "access_level", header: "Access", render: (a) => titleCase(a.access_level) },
              { key: "created_at", header: "Requested", render: (a) => <span className="text-xs">{formatDate(a.created_at)}</span> },
              {
                key: "x", header: "",
                render: (a) => canWrite && (
                  <div className="flex gap-1">
                    <Button size="sm" variant="outline" onClick={() => decide.mutate({ id: a.id, approve: true })}><Check className="h-4 w-4 text-emerald-600" /> Approve</Button>
                    <Button size="sm" variant="outline" onClick={() => decide.mutate({ id: a.id, approve: false })}><X className="h-4 w-4 text-red-600" /> Reject</Button>
                  </div>
                ),
              },
            ]}
          />
        )}
      </Card>
      <AllowlistDialog open={allowOpen} onClose={() => setAllowOpen(false)} fromEvent={fromEvent} />
    </div>
  );
}
