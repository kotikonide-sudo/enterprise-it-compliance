import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Dialog } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { api, download, errorMessage } from "@/lib/api";
import { useToast } from "@/components/ui/toast";

interface Result { created: number; updated: number; errors: string[] }

export function BulkImportDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const toast = useToast();
  const qc = useQueryClient();

  const close = () => { setFile(null); setResult(null); onClose(); };
  const upload = async () => {
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const { data } = await api.post<Result>("/endpoints/import", fd);
      setResult(data);
      qc.invalidateQueries({ predicate: (q) => String(q.queryKey[0]).startsWith("/endpoints") });
    } catch (e) {
      toast.error("Import failed", errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={close}
      title="Import endpoints from CSV"
      description="Rows are matched on asset_tag: existing endpoints are updated, new ones created."
      footer={result ? <Button onClick={close}>Done</Button> : (
        <>
          <Button variant="outline" onClick={close}>Cancel</Button>
          <Button onClick={upload} loading={busy} disabled={!file}>Import</Button>
        </>
      )}
    >
      {result ? (
        <div className="space-y-3">
          <Alert tone={result.errors.length ? "warning" : "info"} title={`${result.created} created, ${result.updated} updated`}>
            {result.errors.length > 0 && `${result.errors.length} row(s) skipped`}
          </Alert>
          {result.errors.length > 0 && (
            <ul className="max-h-48 list-disc overflow-y-auto pl-5 text-xs text-muted-foreground">
              {result.errors.map((e, i) => <li key={i}>{e}</li>)}
            </ul>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          <input type="file" accept=".csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm file:mr-3 file:rounded-md file:border-0 file:bg-muted file:px-3 file:py-1.5 file:text-sm" />
          <p className="text-xs text-muted-foreground">
            Required column: <code>computer_name</code>. Optional: asset_tag, serial_number, manufacturer, model, operating_system, ip_address, mac_address, department (by name), location.{" "}
            <button className="text-primary hover:underline" onClick={() => download("/endpoints/import/template")}>Download template</button>
          </p>
        </div>
      )}
    </Dialog>
  );
}
