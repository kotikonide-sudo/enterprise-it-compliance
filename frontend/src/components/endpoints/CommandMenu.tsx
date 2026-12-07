import { useState } from "react";
import { Play } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { api, errorMessage } from "@/lib/api";

/** Queue an agent command for one or more endpoints. Each action maps to a feature-specific API. */
const ACTIONS: { label: string; path: string; body: (ids: number[]) => unknown }[] = [
  { label: "Run compliance check", path: "/endpoints/commands", body: (ids) => ({ endpoint_ids: ids, command_type: "run_compliance_check" }) },
  { label: "Refresh policies", path: "/endpoints/commands", body: (ids) => ({ endpoint_ids: ids, command_type: "refresh_policies" }) },
  { label: "Collect inventory", path: "/endpoints/commands", body: (ids) => ({ endpoint_ids: ids, command_type: "collect_inventory" }) },
  { label: "Scan for updates", path: "/updates/scan", body: (ids) => ({ endpoint_ids: ids }) },
  { label: "Quick AV scan", path: "/antivirus/scan", body: (ids) => ({ endpoint_ids: ids, scan_type: "quick" }) },
  { label: "Full AV scan", path: "/antivirus/scan", body: (ids) => ({ endpoint_ids: ids, scan_type: "full" }) },
  { label: "Update AV definitions", path: "/antivirus/update-definitions", body: (ids) => ({ endpoint_ids: ids }) },
  { label: "Enable firewall", path: "/firewall/enable", body: (ids) => ({ endpoint_ids: ids }) },
  { label: "Enable BitLocker", path: "/security/bitlocker", body: (ids) => ({ endpoint_ids: ids, action: "enable" }) },
  { label: "Restart agent", path: "/endpoints/commands", body: (ids) => ({ endpoint_ids: ids, command_type: "restart_agent" }) },
];

export function CommandMenu({ endpointIds, onDone }: { endpointIds: number[]; onDone?: () => void }) {
  const [open, setOpen] = useState(false);
  const toast = useToast();
  const qc = useQueryClient();
  const send = useMutation({
    mutationFn: async ({ path, body }: { path: string; body: unknown }) => (await api.post(path, body)).data,
    onSuccess: (res) => {
      toast.success(res?.message ?? "Command queued", "Delivered on the agent's next check-in.");
      qc.invalidateQueries({ predicate: (q) => String(q.queryKey[0]).startsWith("/endpoints") });
      onDone?.();
    },
    onError: (e) => toast.error("Couldn't queue command", errorMessage(e)),
  });

  return (
    <div className="relative">
      <Button size="sm" variant="outline" disabled={!endpointIds.length} loading={send.isPending} onClick={() => setOpen((o) => !o)}>
        {!send.isPending && <Play className="h-4 w-4" />} Actions{endpointIds.length > 1 ? ` (${endpointIds.length})` : ""}
      </Button>
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="absolute right-0 z-20 mt-1 w-56 rounded-md border bg-card py-1 shadow-lg">
            {ACTIONS.map((a) => (
              <button
                key={a.label}
                className="block w-full px-3 py-1.5 text-left text-sm hover:bg-muted"
                onClick={() => { setOpen(false); send.mutate({ path: a.path, body: a.body(endpointIds) }); }}
              >
                {a.label}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
