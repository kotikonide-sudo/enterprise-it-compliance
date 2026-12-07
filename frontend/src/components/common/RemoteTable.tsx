import { useEffect, useState, type ReactNode } from "react";
import { DataTable, type Column } from "./DataTable";
import { useGet } from "@/hooks/useApi";
import { PAGE_SIZE } from "@/lib/constants";
import type { Paginated } from "@/types";

/** Self-contained paginated table for a server endpoint returning Paginated<T>. Page resets when params change. */
export function RemoteTable<T extends { id?: number }>({
  path, params, columns, onRowClick, empty, selectable, selected, onSelectedChange, selectKey, pageSize = PAGE_SIZE,
}: {
  path: string;
  params?: Record<string, unknown>;
  columns: Column<T>[];
  onRowClick?: (row: T) => void;
  empty?: ReactNode;
  selectable?: boolean;
  selected?: Set<number>;
  onSelectedChange?: (s: Set<number>) => void;
  pageSize?: number;
  selectKey?: (row: T) => number;
}) {
  const [page, setPage] = useState(1);
  const paramsKey = JSON.stringify(params ?? {});
  useEffect(() => setPage(1), [paramsKey]);
  const { data, isLoading } = useGet<Paginated<T>>(path, { ...params, page, page_size: pageSize });
  return (
    <DataTable
      columns={columns}
      rows={data?.items}
      loading={isLoading}
      page={data?.page}
      pages={data?.pages}
      total={data?.total}
      onPageChange={setPage}
      onRowClick={onRowClick}
      empty={empty}
      selectable={selectable}
      selected={selected}
      onSelectedChange={onSelectedChange}
      selectKey={selectKey}
    />
  );
}
