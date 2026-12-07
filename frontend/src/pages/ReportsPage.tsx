import { useState } from "react";
import { FileText, Play, Plus, Trash2, Download, Eye } from "lucide-react";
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
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { DetailList } from "@/components/common/DetailList";
import { Table, TBody, TD, TH, THead } from "@/components/ui/table";
import { useGet, useSend } from "@/hooks/useApi";
import { useDepartments } from "@/hooks/useEndpoints";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/components/ui/toast";
import { download, errorMessage } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { ScheduledReport } from "@/types";

interface ReportType { type: string; name: string; description: string }
interface Preview { title: string; columns: string[]; headers: string[]; rows: Record<string, unknown>[]; total_rows: number; summary: Record<string, unknown> }

const CRON_PRESETS = [
  { value: "0 7 * * 1", label: "Weekly, Monday 07:00 UTC" },
  { value: "0 7 * * *", label: "Daily, 07:00 UTC" },
  { value: "0 7 1 * *", label: "Monthly, 1st at 07:00 UTC" },
];

function ReportViewer({ type, params, onClose }: { type: string | null; params: Record<string, unknown>; onClose: () => void }) {
  const { data, isLoading } = useGet<Preview>(type ? `/reports/preview/${type}` : null, { params: JSON.stringify(params), limit: 100 });
  return (
    <Dialog open={!!type} onClose={onClose} size="xl" title={data?.title ?? "Report preview"} description={data ? `Showing ${data.rows.length} of ${data.total_rows} rows` : undefined}>
      {isLoading || !data ? <LoadingSpinner /> : (
        <div className="space-y-4">
          <div className="rounded-md bg-muted/50 p-3"><DetailList columns={3} items={Object.entries(data.summary).map(([k, v]) => [k, String(v)])} /></div>
          {data.rows.length ? (
            <Table>
              <THead><tr>{data.headers.map((h) => <TH key={h}>{h}</TH>)}</tr></THead>
              <TBody>
                {data.rows.map((r, i) => (
                  <tr key={i}>{data.columns.map((c) => <TD key={c} className="text-xs">{r[c] === null || r[c] === undefined ? "—" : typeof r[c] === "boolean" ? (r[c] ? "Yes" : "No") : String(r[c])}</TD>)}</tr>
                ))}
              </TBody>
            </Table>
          ) : <EmptyState title="No rows" />}
        </div>
      )}
    </Dialog>
  );
}

function ScheduleForm({ types, onClose, report }: { types: ReportType[]; onClose: () => void; report?: ScheduledReport }) {
  const [form, setForm] = useState({
    name: report?.name ?? "", report_type: report?.report_type ?? "compliance", schedule_cron: report?.schedule_cron ?? "0 7 * * 1",
    output_format: report?.output_format ?? "pdf", recipients: report?.recipients.join(", ") ?? "", is_enabled: report?.is_enabled ?? true,
  });
  const save = useSend(report ? "put" : "post", report ? `/reports/scheduled/${report.id}` : "/reports/scheduled", { invalidate: ["/reports"], success: "Schedule saved", onSuccess: onClose });
  return (
    <Dialog open onClose={onClose} title={report ? "Edit schedule" : "Schedule a report"} description="Delivered by email; requires the Email integration."
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={save.isPending} disabled={!form.name || !form.recipients}
        onClick={() => save.mutate({ ...form, recipients: form.recipients.split(",").map((r) => r.trim()).filter(Boolean), parameters: report?.parameters ?? {} })}>Save</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Name *" className="sm:col-span-2"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="Report"><Select value={form.report_type} onChange={(e) => setForm({ ...form, report_type: e.target.value })} options={types.map((t) => ({ value: t.type, label: t.name }))} /></Field>
        <Field label="Format"><Select value={form.output_format} onChange={(e) => setForm({ ...form, output_format: e.target.value as "pdf" })} options={[{ value: "pdf", label: "PDF" }, { value: "excel", label: "Excel" }, { value: "csv", label: "CSV" }]} /></Field>
        <Field label="Schedule" className="sm:col-span-2" hint="Or type any 5-field cron expression (UTC).">
          <div className="flex gap-2">
            <Select className="flex-1" value={CRON_PRESETS.some((p) => p.value === form.schedule_cron) ? form.schedule_cron : ""} onChange={(e) => e.target.value && setForm({ ...form, schedule_cron: e.target.value })} options={CRON_PRESETS} placeholder="Custom" />
            <Input className="w-36 font-mono" value={form.schedule_cron} onChange={(e) => setForm({ ...form, schedule_cron: e.target.value })} />
          </div>
        </Field>
        <Field label="Recipients *" className="sm:col-span-2" hint="Comma-separated email addresses"><Input value={form.recipients} onChange={(e) => setForm({ ...form, recipients: e.target.value })} /></Field>
        <Switch checked={form.is_enabled} onChange={(v) => setForm({ ...form, is_enabled: v })} label="Enabled" />
      </div>
    </Dialog>
  );
}

export default function ReportsPage() {
  const { data: types } = useGet<ReportType[]>("/reports/types");
  const { data: scheduled, isLoading: sLoading } = useGet<ScheduledReport[]>("/reports/scheduled");
  const { data: departments } = useDepartments();
  const [tab, setTab] = useState("generate");
  const [department, setDepartment] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [schedule, setSchedule] = useState<ScheduledReport | "new" | null>(null);
  const { can } = useAuth();
  const toast = useToast();
  const canWrite = can("reports", "write");
  const runNow = useSend<{ id: number }>("post", (v) => `/reports/scheduled/${v.id}/run`, { invalidate: ["/reports"] });
  const del = useSend<{ id: number }>("delete", (v) => `/reports/scheduled/${v.id}`, { invalidate: ["/reports"] });
  const params = department ? { department_id: Number(department) } : {};

  const gen = async (type: string, format: string) => {
    setBusy(`${type}-${format}`);
    try {
      await download(`/reports/generate/${type}`, { format, params: JSON.stringify(params) });
    } catch (e) {
      toast.error("Report failed", errorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader title="Reports" description="Download compliance and security reports, or have them emailed on a schedule." />
      <Tabs tabs={[{ value: "generate", label: "Generate" }, { value: "scheduled", label: "Scheduled", count: scheduled?.length }]} value={tab} onChange={setTab} />
      {tab === "generate" ? (
        <>
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted-foreground">Scope:</span>
            <Select className="w-56" value={department} onChange={(e) => setDepartment(e.target.value)} options={(departments ?? []).map((d) => ({ value: d.id, label: d.name }))} placeholder="All departments" />
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {types?.map((t) => (
              <Card key={t.type}>
                <CardHeader><CardTitle className="flex items-center gap-2"><FileText className="h-4 w-4 text-primary" />{t.name}</CardTitle></CardHeader>
                <CardContent className="space-y-3">
                  <p className="text-sm text-muted-foreground">{t.description}</p>
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="ghost" onClick={() => setPreview(t.type)}><Eye className="h-4 w-4" /> Preview</Button>
                    {(["pdf", "excel", "csv"] as const).map((f) => (
                      <Button key={f} size="sm" variant="outline" loading={busy === `${t.type}-${f}`} onClick={() => gen(t.type, f)}>
                        {busy !== `${t.type}-${f}` && <Download className="h-3.5 w-3.5" />}{f === "excel" ? "Excel" : f.toUpperCase()}
                      </Button>
                    ))}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Scheduled reports</CardTitle>
            {canWrite && <Button size="sm" variant="outline" onClick={() => setSchedule("new")}><Plus className="h-4 w-4" /> New schedule</Button>}
          </CardHeader>
          <DataTable
            rows={scheduled}
            loading={sLoading}
            onRowClick={canWrite ? (r) => setSchedule(r) : undefined}
            empty={<EmptyState title="No scheduled reports" />}
            columns={[
              { key: "name", header: "Name", render: (r) => <span className="font-medium">{r.name} {!r.is_enabled && <Badge tone="gray">Paused</Badge>}</span> },
              { key: "report_type", header: "Report", render: (r) => types?.find((t) => t.type === r.report_type)?.name ?? r.report_type },
              { key: "output_format", header: "Format", render: (r) => r.output_format.toUpperCase() },
              { key: "schedule_cron", header: "Schedule", render: (r) => <span className="font-mono text-xs">{CRON_PRESETS.find((p) => p.value === r.schedule_cron)?.label ?? r.schedule_cron}</span> },
              { key: "recipients", header: "Recipients", render: (r) => <span className="text-xs">{r.recipients.join(", ")}</span> },
              { key: "last_run", header: "Last run", render: (r) => <span className="text-xs">{formatDate(r.last_run)}</span> },
              { key: "next_run", header: "Next run", render: (r) => <span className="text-xs">{formatDate(r.next_run)}</span> },
              {
                key: "x", header: "",
                render: (r) => canWrite && (
                  <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
                    <button className="rounded p-1 hover:bg-muted" title="Run now" onClick={() => runNow.mutate({ id: r.id })}><Play className="h-4 w-4" /></button>
                    <button className="rounded p-1 hover:bg-muted hover:text-red-600" title="Delete" onClick={() => del.mutate({ id: r.id })}><Trash2 className="h-4 w-4" /></button>
                  </div>
                ),
              },
            ]}
          />
        </Card>
      )}
      <ReportViewer type={preview} params={params} onClose={() => setPreview(null)} />
      {schedule && types && <ScheduleForm types={types} report={schedule === "new" ? undefined : schedule} onClose={() => setSchedule(null)} />}
    </div>
  );
}
