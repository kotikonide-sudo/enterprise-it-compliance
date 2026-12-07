import { useState } from "react";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { download, errorMessage } from "@/lib/api";
import { useToast } from "@/components/ui/toast";

export function ExportButton({ path, params, formats = ["csv", "excel", "pdf"] }: { path: string; params?: Record<string, unknown>; formats?: ("csv" | "excel" | "pdf")[] }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  const run = async (format: string) => {
    setOpen(false);
    setBusy(true);
    try {
      await download(path, { ...params, format });
    } catch (e) {
      toast.error("Export failed", errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative">
      <Button variant="outline" size="sm" loading={busy} onClick={() => setOpen((o) => !o)}>
        {!busy && <Download className="h-4 w-4" />} Export
      </Button>
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="absolute right-0 z-20 mt-1 w-32 rounded-md border bg-card py-1 shadow-lg">
            {formats.map((f) => (
              <button key={f} className="block w-full px-3 py-1.5 text-left text-sm hover:bg-muted" onClick={() => run(f)}>
                {f === "excel" ? "Excel" : f.toUpperCase()}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
