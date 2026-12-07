import { useState } from "react";
import { Plus, Upload } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { FilterBar } from "@/components/common/SearchFilter";
import { ExportButton } from "@/components/common/ExportButton";
import { StatCard, StatGrid } from "@/components/common/StatCard";
import { EndpointFilters } from "@/components/endpoints/EndpointFilters";
import { EndpointTable } from "@/components/endpoints/EndpointTable";
import { EndpointForm } from "@/components/endpoints/EndpointForm";
import { BulkImportDialog } from "@/components/endpoints/BulkImportDialog";
import { CommandMenu } from "@/components/endpoints/CommandMenu";
import { useEndpoints, useEndpointStats } from "@/hooks/useEndpoints";
import { useListParams } from "@/hooks/useListParams";
import { useAuth } from "@/hooks/useAuth";

const FILTERS = ["status", "compliance", "department_id", "group_id"];

export default function EndpointsPage() {
  const list = useListParams(FILTERS, { sort_by: "computer_name" });
  const { data, isLoading } = useEndpoints(list.apiParams);
  const { data: stats } = useEndpointStats();
  const { can } = useAuth();
  const [formOpen, setFormOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const canWrite = can("endpoints", "write");

  return (
    <div className="space-y-5">
      <PageHeader
        title="Endpoints"
        description="Every managed Windows device and its current compliance."
        actions={
          canWrite && (
            <>
              <Button variant="outline" size="sm" onClick={() => setImportOpen(true)}><Upload className="h-4 w-4" /> Import CSV</Button>
              <Button size="sm" onClick={() => setFormOpen(true)}><Plus className="h-4 w-4" /> Add endpoint</Button>
            </>
          )
        }
      />
      <StatGrid>
        <StatCard label="Total" value={stats?.total ?? 0} />
        <StatCard label="Online" value={stats?.online ?? 0} accent="green" />
        <StatCard label="Offline" value={stats?.offline ?? 0} accent={stats?.offline ? "amber" : "default"} />
        <StatCard label="Maintenance" value={stats?.maintenance ?? 0} />
        <StatCard label="Non-compliant" value={stats?.non_compliant ?? 0} accent={stats?.non_compliant ? "red" : "default"} />
        <StatCard label="Avg. score" value={`${(stats?.average_score ?? 0).toFixed(1)}%`} />
      </StatGrid>
      <Card>
        <FilterBar
          actions={
            <>
              {canWrite && <CommandMenu endpointIds={[...selected]} onDone={() => setSelected(new Set())} />}
              <ExportButton path="/endpoints/export" params={{ department_id: list.filters.department_id || undefined }} />
            </>
          }
        >
          <EndpointFilters list={list} />
        </FilterBar>
        <EndpointTable data={data} loading={isLoading} list={list} selected={selected} onSelectedChange={canWrite ? setSelected : undefined} />
      </Card>
      <EndpointForm open={formOpen} onClose={() => setFormOpen(false)} />
      <BulkImportDialog open={importOpen} onClose={() => setImportOpen(false)} />
    </div>
  );
}
