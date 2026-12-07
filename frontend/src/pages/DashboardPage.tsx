import { RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { EndpointStats } from "@/components/dashboard/EndpointStats";
import { SecurityStats } from "@/components/dashboard/SecurityStats";
import { ComplianceTrend } from "@/components/dashboard/ComplianceTrend";
import { CategoryCompliance, DepartmentCompliance } from "@/components/dashboard/DepartmentCompliance";
import { RecentAlerts } from "@/components/dashboard/RecentAlerts";
import { RecentCheckins } from "@/components/dashboard/RecentCheckins";
import { PolicyViolations } from "@/components/dashboard/PolicyViolations";
import { useGet } from "@/hooks/useApi";
import { errorMessage } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { DashboardSummary } from "@/types";

export default function DashboardPage() {
  const { data, isLoading, isFetching, refetch, error } = useGet<DashboardSummary>("/compliance/dashboard", undefined, { refetchInterval: 60_000 });
  const threshold = data?.compliance_threshold ?? 80;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Dashboard"
        description={data ? `Fleet compliance overview · updated ${formatDate(data.generated_at, "HH:mm:ss")}` : "Fleet compliance overview"}
        actions={
          <Button variant="outline" size="sm" onClick={() => refetch()} loading={isFetching}>
            {!isFetching && <RefreshCw className="h-4 w-4" />} Refresh
          </Button>
        }
      />
      {error && <Alert tone="error" title="Couldn't load dashboard">{errorMessage(error)}</Alert>}
      <EndpointStats data={data} loading={isLoading} />
      <SecurityStats data={data} loading={isLoading} />
      <div className="grid gap-4 xl:grid-cols-2">
        <ComplianceTrend threshold={threshold} />
        <CategoryCompliance data={data?.category_compliance} loading={isLoading} threshold={threshold} />
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <DepartmentCompliance threshold={threshold} />
        <RecentAlerts />
        <PolicyViolations />
      </div>
      <RecentCheckins threshold={threshold} />
    </div>
  );
}
