import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { useDebounce } from "./useDebounce";
import { PAGE_SIZE } from "@/lib/constants";

/**
 * List state (page, search, sort, filters) kept in the URL so views are linkable and survive reload.
 * `apiParams` is ready to pass to useGet, with search debounced.
 */
export function useListParams(filterKeys: string[] = [], defaults: { sort_by?: string; sort_dir?: "asc" | "desc" } = {}) {
  const [sp, setSp] = useSearchParams();
  const page = Number(sp.get("page") || 1);
  const search = sp.get("search") ?? "";
  const sortBy = sp.get("sort_by") ?? defaults.sort_by;
  const sortDir = (sp.get("sort_dir") as "asc" | "desc") ?? defaults.sort_dir ?? "asc";
  const filters = useMemo(() => Object.fromEntries(filterKeys.map((k) => [k, sp.get(k) ?? ""])), [sp, filterKeys]);
  const debouncedSearch = useDebounce(search);

  const update = useCallback(
    (changes: Record<string, string | number | undefined>, resetPage = true) => {
      setSp(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [k, v] of Object.entries(changes)) {
            if (v === undefined || v === "") next.delete(k);
            else next.set(k, String(v));
          }
          if (resetPage && !("page" in changes)) next.delete("page");
          return next;
        },
        { replace: true },
      );
    },
    [setSp],
  );

  const apiParams = useMemo(
    () => ({ page, page_size: PAGE_SIZE, search: debouncedSearch, sort_by: sortBy, sort_dir: sortDir, ...filters }),
    [page, debouncedSearch, sortBy, sortDir, filters],
  );

  return {
    page, search, sortBy, sortDir, filters, apiParams,
    setPage: (p: number) => update({ page: p }, false),
    setSearch: (s: string) => update({ search: s }),
    setFilter: (k: string, v: string) => update({ [k]: v }),
    setSort: (k: string, d: "asc" | "desc") => update({ sort_by: k, sort_dir: d }),
    get: (k: string) => sp.get(k) ?? "",
    set: (k: string, v: string) => update({ [k]: v }, false),
  };
}
