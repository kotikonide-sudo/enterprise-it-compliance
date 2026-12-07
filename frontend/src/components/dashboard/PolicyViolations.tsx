import { Link } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { useGet } from "@/hooks/useApi";
import { CATEGORY_LABELS } from "@/lib/constants";

interface Violation {
  policy_id: number;
  policy_name: string;
  category: string;
  violations: number;
}

export function PolicyViolations() {
  const { data, isLoading } = useGet<Violation[]>("/compliance/violations", { limit: 6 });
  const max = Math.max(1, ...(data ?? []).map((v) => v.violations));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Top policy violations</CardTitle>
        <Link to="/policies?tab=violations" className="text-xs text-primary hover:underline">Details</Link>
      </CardHeader>
      <CardContent className="p-0">
        {isLoading ? <LoadingSpinner /> : !data?.length ? (
          <EmptyState title="No violations" description="All reporting endpoints meet their policies." />
        ) : (
          <ul className="divide-y">
            {data.map((v) => (
              <li key={v.policy_id}>
                <Link to={`/policies/${v.policy_id}`} className="block px-4 py-2.5 hover:bg-muted/40">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm">{v.policy_name}</span>
                    <span className="text-sm font-semibold tabular-nums text-red-600">{v.violations}</span>
                  </div>
                  <div className="mt-1 flex items-center gap-2">
                    <Badge tone="gray">{CATEGORY_LABELS[v.category] ?? v.category}</Badge>
                    <div className="h-1.5 flex-1 rounded-full bg-muted">
                      <div className="h-full rounded-full bg-red-500" style={{ width: `${(v.violations / max) * 100}%` }} />
                    </div>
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
