import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Tabs } from "@/components/ui/tabs";
import { FilterBar, FilterSelect, SearchInput, toOptions } from "@/components/common/SearchFilter";
import { PolicyTable } from "@/components/policies/PolicyTable";
import { PolicyForm } from "@/components/policies/PolicyForm";
import { PolicyViolationsList } from "@/components/policies/PolicyViolations";
import { PolicyExceptions } from "@/components/policies/PolicyExceptions";
import { usePolicies } from "@/hooks/usePolicies";
import { useListParams } from "@/hooks/useListParams";
import { useAuth } from "@/hooks/useAuth";
import { CATEGORY_LABELS, DEPLOYMENT_STATUSES, POLICY_CATEGORIES } from "@/lib/constants";

const FILTERS = ["category", "deployment_status", "tab"];

export default function PoliciesPage() {
  const list = useListParams(FILTERS);
  const tab = list.filters.tab || "policies";
  const { tab: _t, ...policyFilters } = list.apiParams as Record<string, unknown>;
  const { data, isLoading } = usePolicies(policyFilters);
  const { can } = useAuth();
  const navigate = useNavigate();
  const [formOpen, setFormOpen] = useState(false);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Policies"
        description="Define what compliant means, target it at endpoints, and roll it out in stages."
        actions={can("policies", "write") && <Button size="sm" onClick={() => setFormOpen(true)}><Plus className="h-4 w-4" /> New policy</Button>}
      />
      <Tabs
        tabs={[{ value: "policies", label: "Policies", count: data?.total }, { value: "violations", label: "Violations" }, { value: "exceptions", label: "Exceptions" }]}
        value={tab}
        onChange={(v) => list.set("tab", v === "policies" ? "" : v)}
      />
      <Card>
        {tab === "policies" && (
          <>
            <FilterBar>
              <SearchInput value={list.search} onChange={list.setSearch} placeholder="Name or ID…" />
              <FilterSelect value={list.filters.category} onChange={(v) => list.setFilter("category", v)} options={toOptions(POLICY_CATEGORIES, (c) => CATEGORY_LABELS[c])} placeholder="All categories" />
              <FilterSelect value={list.filters.deployment_status} onChange={(v) => list.setFilter("deployment_status", v)} options={toOptions(DEPLOYMENT_STATUSES)} placeholder="All stages" />
            </FilterBar>
            <PolicyTable data={data} loading={isLoading} onPageChange={list.setPage} />
          </>
        )}
        {tab === "violations" && <PolicyViolationsList />}
        {tab === "exceptions" && <PolicyExceptions />}
      </Card>
      <PolicyForm open={formOpen} onClose={() => setFormOpen(false)} onCreated={(p) => navigate(`/policies/${p.id}`)} />
    </div>
  );
}
