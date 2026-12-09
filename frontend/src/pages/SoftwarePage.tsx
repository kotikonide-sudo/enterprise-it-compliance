import { useState } from "react";
import { Link } from "react-router-dom";
import { Ban, CheckCircle2, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/label";
import { Tabs } from "@/components/ui/tabs";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { DataTable } from "@/components/common/DataTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { FilterBar, SearchInput } from "@/components/common/SearchFilter";
import { ExportButton } from "@/components/common/ExportButton";
import { EmptyState } from "@/components/common/EmptyState";
import { useGet, useSend } from "@/hooks/useApi";
import { useDebounce } from "@/hooks/useDebounce";
import { useAuth } from "@/hooks/useAuth";
import { formatDate } from "@/lib/utils";

interface Overview { unique_titles: number; total_installs: number; blocked_installs: number; endpoints_with_blocked: number; top_titles: { name: string; install_count: number }[] }
interface CatalogRow { name: string; publisher?: string; install_count: number; versions: string[]; list_status?: string | null }
interface Catalog { items: CatalogRow[]; total: number; page: number; pages: number }
interface ListEntry { id: number; name: string; publisher?: string; list_type: string; reason?: string; violation_count: number; created_at?: string }

export default function SoftwarePage() {
  const { data: o, isLoading } = useGet<Overview>("/software/overview");
  const [tab, setTab] = useState("catalog");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const q = useDebounce(search);
  const { data: catalog, isLoading: cLoading } = useGet<Catalog>(tab === "catalog" ? "/software/catalog" : null, { search: q, page, page_size: 50 });
  const { data: lists, isLoading: lLoading } = useGet<ListEntry[]>(tab === "lists" ? "/software/lists" : null);
  const [title, setTitle] = useState<string | null>(null);
  const { data: installs } = useGet<{ endpoint_id: number; computer_name: string; version: string; install_date?: string }[]>(title ? "/software/catalog/endpoints" : null, { name: title });
  const { can } = useAuth();
  const canWrite = can("software", "write");

  const [entry, setEntry] = useState<{ name: string; publisher: string; list_type: string; reason: string } | null>(null);
  const add = useSend("post", "/software/lists", { invalidate: ["/software"], success: "List updated", onSuccess: () => setEntry(null) });
  const remove = useSend<{ id: number }>("delete", (v) => `/software/lists/${v.id}`, { invalidate: ["/software"] });

  return (
    <div className="space-y-5">
      <PageHeader title="Software" description="Installed applications across the fleet and the allow/block lists agents enforce." />
      <StatGrid>
        <StatCard label="Unique titles" value={o?.unique_titles ?? 0} loading={isLoading} />
        <StatCard label="Install records" value={o?.total_installs ?? 0} loading={isLoading} />
        <StatCard label="Blocked installs" value={o?.blocked_installs ?? 0} accent={o?.blocked_installs ? "red" : "green"} loading={isLoading} />
        <StatCard label="Endpoints with blocked" value={o?.endpoints_with_blocked ?? 0} accent={o?.endpoints_with_blocked ? "red" : "default"} loading={isLoading} />
      </StatGrid>
      <Tabs tabs={[{ value: "catalog", label: "Catalog" }, { value: "lists", label: "Allow / Block lists" }]} value={tab} onChange={setTab} />
      <Card>
        {tab === "catalog" ? (
          <>
            <FilterBar actions={<ExportButton path="/software/inventory/export" params={{ search: search || undefined }} />}><SearchInput value={search} onChange={(v) => { setSearch(v); setPage(1); }} placeholder="Software name…" /></FilterBar>
            <DataTable
              rows={catalog?.items.map((c, i) => ({ ...c, id: i }))}
              loading={cLoading}
              page={catalog?.page}
              pages={catalog?.pages}
              total={catalog?.total}
              onPageChange={setPage}
              onRowClick={(c) => setTitle(c.name)}
              columns={[
                { key: "name", header: "Name", className: "font-medium" },
                { key: "publisher", header: "Publisher", className: "text-xs" },
                { key: "install_count", header: "Endpoints", className: "tabular-nums" },
                { key: "versions", header: "Versions", render: (c) => <span className="text-xs text-muted-foreground">{c.versions.slice(0, 3).join(", ")}{c.versions.length > 3 ? ` +${c.versions.length - 3}` : ""}</span> },
                { key: "list_status", header: "List", render: (c) => c.list_status ? <StatusBadge value={c.list_status} label={c.list_status === "block" ? "Blocked" : "Allowed"} /> : "—" },
                {
                  key: "x", header: "",
                  render: (c) => canWrite && !c.list_status && (
                    <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
                      <Button size="sm" variant="ghost" title="Block" onClick={() => setEntry({ name: c.name, publisher: c.publisher ?? "", list_type: "block", reason: "" })}><Ban className="h-4 w-4 text-red-600" /></Button>
                      <Button size="sm" variant="ghost" title="Allow" onClick={() => setEntry({ name: c.name, publisher: c.publisher ?? "", list_type: "allow", reason: "" })}><CheckCircle2 className="h-4 w-4 text-emerald-600" /></Button>
                    </div>
                  ),
                },
              ]}
            />
          </>
        ) : (
          <>
            {canWrite && <FilterBar actions={<Button size="sm" onClick={() => setEntry({ name: "", publisher: "", list_type: "block", reason: "" })}>Add entry</Button>}><span className="text-sm text-muted-foreground">Block entries match by case-insensitive name substring (and publisher, if set).</span></FilterBar>}
            <DataTable
              rows={lists}
              loading={lLoading}
              empty={<EmptyState title="No entries" description="Block a title from the catalog, or add an entry manually." />}
              columns={[
                { key: "list_type", header: "List", render: (e) => <StatusBadge value={e.list_type} label={e.list_type === "block" ? "Block" : "Allow"} /> },
                { key: "name", header: "Name match", className: "font-medium" },
                { key: "publisher", header: "Publisher", className: "text-xs" },
                { key: "reason", header: "Reason", className: "text-xs text-muted-foreground" },
                { key: "violation_count", header: "Endpoints affected", render: (e) => e.list_type === "block" ? <span className={e.violation_count ? "font-semibold text-red-600" : ""}>{e.violation_count}</span> : "—" },
                { key: "created_at", header: "Added", render: (e) => <span className="text-xs">{formatDate(e.created_at, "yyyy-MM-dd")}</span> },
                { key: "x", header: "", render: (e) => canWrite && <button className="rounded p-1 hover:bg-muted hover:text-red-600" onClick={() => remove.mutate({ id: e.id })} aria-label="Remove"><Trash2 className="h-4 w-4" /></button> },
              ]}
            />
          </>
        )}
      </Card>
      <Dialog open={!!title} onClose={() => setTitle(null)} title={title ?? ""} description={`Installed on ${installs?.length ?? "…"} endpoint(s)`}>
        <ul className="divide-y text-sm">
          {installs?.map((i) => (
            <li key={i.endpoint_id} className="flex justify-between py-2">
              <Link to={`/endpoints/${i.endpoint_id}?tab=software`} className="text-primary hover:underline">{i.computer_name}</Link>
              <span className="text-xs text-muted-foreground">{i.version}</span>
            </li>
          ))}
        </ul>
      </Dialog>
      <Dialog
        open={!!entry}
        onClose={() => setEntry(null)}
        title={entry?.list_type === "block" ? "Block software" : "Allow software"}
        description={entry?.list_type === "block" ? "Endpoints with a match raise a high-severity alert; enforce-mode software policies can uninstall it." : undefined}
        footer={<><Button variant="outline" onClick={() => setEntry(null)}>Cancel</Button><Button loading={add.isPending} disabled={!entry?.name} variant={entry?.list_type === "block" ? "destructive" : "default"} onClick={() => add.mutate(entry)}>Save</Button></>}
      >
        {entry && (
          <div className="space-y-3">
            <Field label="List"><Select value={entry.list_type} onChange={(e) => setEntry({ ...entry, list_type: e.target.value })} options={[{ value: "block", label: "Block" }, { value: "allow", label: "Allow" }]} /></Field>
            <Field label="Name match *"><Input value={entry.name} onChange={(e) => setEntry({ ...entry, name: e.target.value })} /></Field>
            <Field label="Publisher (optional)"><Input value={entry.publisher} onChange={(e) => setEntry({ ...entry, publisher: e.target.value })} /></Field>
            <Field label="Reason"><Input value={entry.reason} onChange={(e) => setEntry({ ...entry, reason: e.target.value })} /></Field>
          </div>
        )}
      </Dialog>
    </div>
  );
}
