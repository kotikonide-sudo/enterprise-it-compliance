import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { useGet, useSend } from "@/hooks/useApi";
import { SEVERITIES } from "@/lib/constants";
import { titleCase } from "@/lib/utils";
import type { EscalationRule } from "@/types";

export function EscalationRules({ canWrite }: { canWrite: boolean }) {
  const { data, isLoading } = useGet<EscalationRule[]>("/alerts/escalation-rules");
  const [rules, setRules] = useState<(EscalationRule & { emails: string })[]>([]);
  useEffect(() => { if (data) setRules(data.map((r) => ({ ...r, emails: r.notify_emails.join(", ") }))); }, [data]);
  const save = useSend("put", "/alerts/escalation-rules", { invalidate: ["/alerts/escalation-rules"], success: "Escalation rules saved" });
  const update = (i: number, patch: Partial<EscalationRule & { emails: string }>) => setRules((r) => r.map((x, j) => (i === j ? { ...x, ...patch } : x)));

  if (isLoading) return <LoadingSpinner />;
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Escalation rules</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">Checked every 5 minutes. An alert still <b>open</b> after the delay is emailed and noted once per rule.</p>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {rules.map((r, i) => (
          <div key={i} className="flex flex-wrap items-center gap-2 text-sm">
            <span>When a</span>
            <Select className="h-8 w-28" value={r.severity} disabled={!canWrite} onChange={(e) => update(i, { severity: e.target.value as EscalationRule["severity"] })} options={SEVERITIES.map((s) => ({ value: s, label: titleCase(s) }))} />
            <span>alert is unacknowledged for</span>
            <Input className="h-8 w-20" type="number" min={1} value={r.unacknowledged_minutes} disabled={!canWrite} onChange={(e) => update(i, { unacknowledged_minutes: Number(e.target.value) })} />
            <span>min, email</span>
            <Input className="h-8 min-w-[220px] flex-1" placeholder="soc@example.com, oncall@example.com" value={r.emails} disabled={!canWrite} onChange={(e) => update(i, { emails: e.target.value })} />
            {canWrite && <button className="rounded p-1 hover:bg-muted hover:text-red-600" onClick={() => setRules(rules.filter((_, j) => j !== i))} aria-label="Remove rule"><Trash2 className="h-4 w-4" /></button>}
          </div>
        ))}
        {!rules.length && <p className="text-sm text-muted-foreground">No escalation rules.</p>}
        {canWrite && (
          <div className="flex gap-2 pt-2">
            <Button size="sm" variant="outline" onClick={() => setRules([...rules, { severity: "critical", unacknowledged_minutes: 30, notify_emails: [], emails: "" }])}><Plus className="h-4 w-4" /> Add rule</Button>
            <Button size="sm" loading={save.isPending}
              onClick={() => save.mutate(rules.map(({ emails, ...r }) => ({ ...r, notify_emails: emails.split(",").map((e) => e.trim()).filter(Boolean) })))}>Save rules</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
