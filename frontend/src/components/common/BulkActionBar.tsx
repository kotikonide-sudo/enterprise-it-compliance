import type { ReactNode } from "react";

/** Inline bar that appears when table rows are selected. */
export function BulkActionBar({ count, onClear, children }: { count: number; onClear: () => void; children: ReactNode }) {
  if (!count) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 border-b bg-primary/5 px-3 py-2 text-sm">
      <span className="font-medium">{count} selected</span>
      <button className="text-xs text-muted-foreground hover:underline" onClick={onClear}>Clear</button>
      <div className="ml-auto flex flex-wrap gap-2">{children}</div>
    </div>
  );
}
