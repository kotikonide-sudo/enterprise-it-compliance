import { useState } from "react";
import { Link } from "react-router-dom";
import { Dialog } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Field } from "@/components/ui/label";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DetailList } from "@/components/common/DetailList";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { useAlert } from "@/hooks/useAlerts";
import { useGet, useSend } from "@/hooks/useApi";
import { formatDate, timeAgo, titleCase } from "@/lib/utils";
import type { Paginated, User } from "@/types";

export function AlertDetail({ id, onClose, canWrite }: { id: number | null; onClose: () => void; canWrite: boolean }) {
  const { data: a, isLoading } = useAlert(id);
  const { data: users } = useGet<Paginated<User>>(id && canWrite ? "/users" : null, { page_size: 200, is_active: true }, { retry: false });
  const [note, setNote] = useState("");
  const [resolution, setResolution] = useState("");
  const opts = { invalidate: ["/alerts", "/compliance"] };
  const patch = useSend("patch", `/alerts/${id}`, opts);
  const ack = useSend("post", `/alerts/${id}/acknowledge`, { ...opts, success: "Alert acknowledged" });
  const resolve = useSend("post", `/alerts/${id}/resolve`, { ...opts, success: "Alert resolved", onSuccess: () => setResolution("") });
  const addNote = useSend("post", `/alerts/${id}/notes`, { invalidate: ["/alerts"], onSuccess: () => setNote("") });
  const active = a && ["open", "acknowledged", "investigating"].includes(a.status);

  return (
    <Dialog open={id !== null} onClose={onClose} size="lg" title={a?.title ?? "Alert"} description={a ? `#${a.id} · ${titleCase(a.alert_type)}` : undefined}>
      {isLoading || !a ? <LoadingSpinner /> : (
        <div className="space-y-5">
          <DetailList columns={3} items={[
            ["Severity", <StatusBadge value={a.severity} />],
            ["Status", <StatusBadge value={a.status} />],
            ["Endpoint", a.endpoint_id ? <Link to={`/endpoints/${a.endpoint_id}`} className="text-primary hover:underline" onClick={onClose}>{a.computer_name}</Link> : null],
            ["Raised", `${formatDate(a.created_at)} (${timeAgo(a.created_at)})`],
            ["Acknowledged", formatDate(a.acknowledged_at)],
            ["Resolved", formatDate(a.resolved_at)],
            ["Assignee", a.assignee_name],
            ["Muted", a.is_muted ? "Yes" : "No"],
            ["Policy", a.policy_id ? <Link to={`/policies/${a.policy_id}`} className="text-primary hover:underline" onClick={onClose}>#{a.policy_id}</Link> : null],
          ]} />
          {a.description && <p className="whitespace-pre-wrap rounded-md bg-muted/50 p-3 text-sm">{a.description}</p>}
          {a.resolution_notes && <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm dark:border-emerald-500/30 dark:bg-emerald-500/10"><p className="text-xs font-medium">Resolution</p>{a.resolution_notes}</div>}

          {canWrite && (
            <div className="flex flex-wrap items-end gap-2 border-t pt-4">
              {a.status === "open" && <Button size="sm" loading={ack.isPending} onClick={() => ack.mutate(undefined)}>Acknowledge</Button>}
              {active && a.status !== "investigating" && <Button size="sm" variant="outline" onClick={() => patch.mutate({ status: "investigating" })}>Start investigating</Button>}
              {!active && <Button size="sm" variant="outline" onClick={() => patch.mutate({ status: "open" })}>Reopen</Button>}
              <Button size="sm" variant="outline" onClick={() => patch.mutate({ is_muted: !a.is_muted })}>{a.is_muted ? "Unmute" : "Mute"}</Button>
              {users && (
                <Select className="h-8 w-48 text-xs" value={a.assigned_to ?? ""} placeholder="Unassigned" onChange={(e) => patch.mutate({ assigned_to: e.target.value ? Number(e.target.value) : null })}
                  options={users.items.map((u) => ({ value: u.id, label: u.full_name }))} />
              )}
            </div>
          )}
          {canWrite && active && (
            <div className="flex items-end gap-2">
              <Field label="Resolve with note" className="flex-1"><Textarea className="min-h-[60px]" value={resolution} onChange={(e) => setResolution(e.target.value)} placeholder="What fixed it?" /></Field>
              <Button size="sm" loading={resolve.isPending} disabled={!resolution.trim()} onClick={() => resolve.mutate({ resolution_notes: resolution })}>Resolve</Button>
            </div>
          )}

          <div className="border-t pt-4">
            <p className="mb-2 text-sm font-semibold">Activity</p>
            <ol className="space-y-3">
              {a.notes.map((n) => (
                <li key={n.id} className="text-sm">
                  <span className="font-medium">{n.username}</span> <span className="text-xs text-muted-foreground">{timeAgo(n.created_at)}</span>
                  <p className="whitespace-pre-wrap text-muted-foreground">{n.note}</p>
                </li>
              ))}
              {!a.notes.length && <li className="text-sm text-muted-foreground">No activity yet.</li>}
            </ol>
            {canWrite && (
              <div className="mt-3 flex items-end gap-2">
                <Textarea className="min-h-[60px] flex-1" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a note…" />
                <Button size="sm" variant="outline" loading={addNote.isPending} disabled={!note.trim()} onClick={() => addNote.mutate({ note })}>Add note</Button>
              </div>
            )}
          </div>
        </div>
      )}
    </Dialog>
  );
}
