import { Link } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { useGet } from "@/hooks/useApi";
import { timeAgo } from "@/lib/utils";
import type { Alert } from "@/types";

export function RecentAlerts() {
  const { data, isLoading } = useGet<Alert[]>("/compliance/recent-alerts", { limit: 8 }, { refetchInterval: 60_000 });
  return (
    <Card>
      <CardHeader>
        <CardTitle>Active alerts</CardTitle>
        <Link to="/alerts" className="text-xs text-primary hover:underline">View all</Link>
      </CardHeader>
      <CardContent className="p-0">
        {isLoading ? <LoadingSpinner /> : !data?.length ? (
          <EmptyState title="No active alerts" description="Everything looks healthy." />
        ) : (
          <ul className="divide-y">
            {data.map((a) => (
              <li key={a.id}>
                <Link to={`/alerts?id=${a.id}`} className="flex items-start gap-3 px-4 py-2.5 hover:bg-muted/40">
                  <StatusBadge value={a.severity} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm">{a.title}</p>
                    <p className="text-xs text-muted-foreground">{timeAgo(a.created_at)}</p>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
