import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight, ArrowUpDown } from "lucide-react";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "./EmptyState";
import { cn } from "@/lib/utils";

export interface Column<T> {
  key: string;
  header: string;
  render?: (row: T) => ReactNode;
  className?: string;
  sortable?: boolean;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[] | undefined;
  loading?: boolean;
  rowKey?: (row: T) => string | number;
  onRowClick?: (row: T) => void;
  // Server-side pagination (omit for client-side lists)
  page?: number;
  pages?: number;
  total?: number;
  onPageChange?: (page: number) => void;
  sortBy?: string;
  sortDir?: "asc" | "desc";
  onSort?: (key: string, dir: "asc" | "desc") => void;
  selectable?: boolean;
  selected?: Set<number>;
  onSelectedChange?: (s: Set<number>) => void;
  empty?: ReactNode;
  /** Id used for selection; defaults to row.id. Use endpoint_id for per-endpoint status rows. */
  selectKey?: (row: T) => number;
}

export function DataTable<T extends { id?: number }>({
  columns, rows, loading, rowKey = (r) => (r as any).id, onRowClick, page, pages, total, onPageChange,
  sortBy, sortDir, onSort, selectable, selected, onSelectedChange, empty, selectKey = (r) => r.id as number,
}: DataTableProps<T>) {
  const ids = (rows ?? []).map(selectKey);
  const allSelected = selectable && ids.length > 0 && ids.every((id) => selected?.has(id));

  const toggleAll = () => {
    const next = new Set(selected);
    ids.forEach((id) => (allSelected ? next.delete(id) : next.add(id)));
    onSelectedChange?.(next);
  };
  const toggle = (id: number) => {
    const next = new Set(selected);
    next.has(id) ? next.delete(id) : next.add(id);
    onSelectedChange?.(next);
  };

  return (
    <div>
      <Table>
        <THead>
          <tr>
            {selectable && (
              <TH className="w-8">
                <input type="checkbox" aria-label="Select all" checked={!!allSelected} onChange={toggleAll} />
              </TH>
            )}
            {columns.map((c) => (
              <TH key={c.key} className={c.className}>
                {c.sortable && onSort ? (
                  <button
                    className="inline-flex items-center gap-1 uppercase hover:text-foreground"
                    onClick={() => onSort(c.key, sortBy === c.key && sortDir === "asc" ? "desc" : "asc")}
                  >
                    {c.header}
                    <ArrowUpDown className={cn("h-3 w-3", sortBy === c.key ? "opacity-100" : "opacity-40")} />
                  </button>
                ) : (
                  c.header
                )}
              </TH>
            ))}
          </tr>
        </THead>
        <TBody>
          {loading && !rows?.length
            ? Array.from({ length: 6 }).map((_, i) => (
                <tr key={i}>
                  {selectable && <TD />}
                  {columns.map((c) => (
                    <TD key={c.key}>
                      <Skeleton className="h-4 w-full max-w-[160px]" />
                    </TD>
                  ))}
                </tr>
              ))
            : rows?.map((row) => (
                <TR key={rowKey(row)} onClick={onRowClick ? () => onRowClick(row) : undefined} className={cn(onRowClick && "cursor-pointer")}>
                  {selectable && (
                    <TD onClick={(e) => e.stopPropagation()}>
                      <input type="checkbox" aria-label="Select row" checked={selected?.has(selectKey(row)) ?? false} onChange={() => toggle(selectKey(row))} />
                    </TD>
                  )}
                  {columns.map((c) => (
                    <TD key={c.key} className={c.className}>
                      {c.render ? c.render(row) : ((row as any)[c.key] ?? "—")}
                    </TD>
                  ))}
                </TR>
              ))}
        </TBody>
      </Table>
      {!loading && rows?.length === 0 && (empty ?? <EmptyState title="No results" description="Nothing matches the current filters." />)}
      {onPageChange && pages !== undefined && pages > 0 && (
        <div className="flex items-center justify-between border-t px-3 py-2 text-sm text-muted-foreground">
          <span>
            {total} result{total === 1 ? "" : "s"}
            {selectable && selected && selected.size > 0 && ` · ${selected.size} selected`}
          </span>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="icon" className="h-8 w-8" disabled={(page ?? 1) <= 1} onClick={() => onPageChange((page ?? 1) - 1)} aria-label="Previous page">
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <span>
              Page {page} of {pages}
            </span>
            <Button variant="outline" size="icon" className="h-8 w-8" disabled={(page ?? 1) >= pages} onClick={() => onPageChange((page ?? 1) + 1)} aria-label="Next page">
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
