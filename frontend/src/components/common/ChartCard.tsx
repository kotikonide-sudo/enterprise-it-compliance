import type { ReactNode } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export function ChartCard({ title, action, children, loading, height = 260, className }: { title: string; action?: ReactNode; children: ReactNode; loading?: boolean; height?: number; className?: string }) {
  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {action}
      </CardHeader>
      <CardContent>
        <div style={{ height }}>{loading ? <Skeleton className="h-full w-full" /> : children}</div>
      </CardContent>
    </Card>
  );
}

// Shared chart colors (work on light and dark backgrounds)
export const CHART = {
  primary: "#3b82f6",
  good: "#10b981",
  warn: "#f59e0b",
  bad: "#ef4444",
  muted: "#94a3b8",
  series: ["#3b82f6", "#10b981", "#f59e0b", "#8b5cf6", "#ef4444", "#06b6d4", "#ec4899", "#84cc16"],
  severity: { critical: "#dc2626", high: "#f97316", medium: "#f59e0b", low: "#3b82f6" } as Record<string, string>,
};

export const tooltipStyle = {
  contentStyle: { background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 6, fontSize: 12 },
  labelStyle: { color: "hsl(var(--foreground))" },
};
