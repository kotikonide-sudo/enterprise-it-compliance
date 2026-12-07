import { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartCard, CHART, tooltipStyle } from "@/components/common/ChartCard";
import { EmptyState } from "@/components/common/EmptyState";
import { useGet } from "@/hooks/useApi";
import type { TrendPoint } from "@/types";

export function ComplianceTrend({ threshold = 80 }: { threshold?: number }) {
  const [days, setDays] = useState(30);
  const { data, isLoading } = useGet<TrendPoint[]>("/compliance/trend", { days });
  return (
    <ChartCard
      title="Compliance trend"
      loading={isLoading}
      action={
        <div className="flex gap-1 text-xs">
          {[7, 30, 90].map((d) => (
            <button key={d} onClick={() => setDays(d)} className={`rounded px-2 py-1 ${days === d ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`}>
              {d}d
            </button>
          ))}
        </div>
      }
    >
      {data && data.length === 0 ? (
        <EmptyState title="No history yet" description="Scores are recorded as agents check in." />
      ) : (
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ left: -20, right: 8, top: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
            <XAxis dataKey="date" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} tickFormatter={(d: string) => d.slice(5)} />
            <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <Tooltip {...tooltipStyle} formatter={(v: number) => [`${v.toFixed(1)}%`, "Average score"]} />
            <ReferenceLine y={threshold} stroke={CHART.warn} strokeDasharray="4 4" label={{ value: "Threshold", fontSize: 10, fill: CHART.warn, position: "insideTopRight" }} />
            <Line type="monotone" dataKey="average_score" stroke={CHART.primary} strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      )}
    </ChartCard>
  );
}
