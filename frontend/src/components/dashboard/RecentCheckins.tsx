import { Link } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ComplianceScore } from "@/components/common/ComplianceScore";
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { useGet } from "@/hooks/useApi";
import { timeAgo } from "@/lib/utils";

interface Checkin {
  endpoint_id: number;
  computer_name: string;
  last_checkin: string;
  status: string;
  compliance_score: number;
}

export function RecentCheckins({ threshold }: { threshold?: number }) {
  const { data, isLoading } = useGet<Checkin[]>("/compliance/recent-checkins", { limit: 8 }, { refetchInterval: 60_000 });
  return (
    <Card>
      <CardHeader>
        <CardTitle>Recent check-ins</CardTitle>
        <Link to="/endpoints" className="text-xs text-primary hover:underline">All endpoints</Link>
      </CardHeader>
      <CardContent className="p-0">
        {isLoading ? <LoadingSpinner /> : !data?.length ? (
          <EmptyState title="No agents have checked in" />
        ) : (
          <ul className="divide-y">
            {data.map((c) => (
              <li key={c.endpoint_id}>
                <Link to={`/endpoints/${c.endpoint_id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-muted/40">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{c.computer_name}</p>
                    <p className="text-xs text-muted-foreground">{timeAgo(c.last_checkin)}</p>
                  </div>
                  <StatusBadge value={c.status} />
                  <div className="w-28"><ComplianceScore score={c.compliance_score} threshold={threshold} /></div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
