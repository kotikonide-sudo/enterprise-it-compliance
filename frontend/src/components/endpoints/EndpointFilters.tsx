import { FilterSelect, SearchInput, toOptions } from "@/components/common/SearchFilter";
import { ENDPOINT_STATUSES } from "@/lib/constants";
import { useDepartments, useGroups } from "@/hooks/useEndpoints";
import type { useListParams } from "@/hooks/useListParams";

export function EndpointFilters({ list }: { list: ReturnType<typeof useListParams> }) {
  const { data: departments } = useDepartments();
  const { data: groups } = useGroups();
  return (
    <>
      <SearchInput value={list.search} onChange={list.setSearch} placeholder="Name, IP, serial, user…" />
      <FilterSelect value={list.filters.status} onChange={(v) => list.setFilter("status", v)} options={toOptions(ENDPOINT_STATUSES)} placeholder="All statuses" />
      <FilterSelect
        value={list.filters.compliance}
        onChange={(v) => list.setFilter("compliance", v)}
        options={[{ value: "compliant", label: "Compliant" }, { value: "non_compliant", label: "Non-compliant" }]}
        placeholder="Any compliance"
      />
      <FilterSelect value={list.filters.department_id} onChange={(v) => list.setFilter("department_id", v)} options={(departments ?? []).map((d) => ({ value: d.id, label: d.name }))} placeholder="All departments" />
      <FilterSelect value={list.filters.group_id} onChange={(v) => list.setFilter("group_id", v)} options={(groups ?? []).map((g) => ({ value: g.id, label: g.name }))} placeholder="All groups" />
    </>
  );
}
