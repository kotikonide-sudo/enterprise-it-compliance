import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartCard, CHART, tooltipStyle } from "@/components/common/ChartCard";
import { EmptyState } from "@/components/common/EmptyState";
import { useGet } from "@/hooks/useApi";
import { CATEGORY_LABELS } from "@/lib/constants";
import type { DepartmentCompliance as Dept } from "@/types";

const colorFor = (v: number, t: number) => (v >= t ? CHART.good : v >= t - 20 ? CHART.warn : CHART.bad);

export function DepartmentCompliance({ threshold = 80 }: { threshold?: number }) {
  const { data, isLoading } = useGet<Dept[]>("/compliance/departments");
  return (
    <ChartCard title="Compliance by department" loading={isLoading}>
      {data && data.length === 0 ? (
        <EmptyState title="No endpoints yet" />
      ) : (
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ left: 10, right: 16 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" horizontal={false} />
            <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <YAxis type="category" dataKey="department_name" width={100} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <Tooltip {...tooltipStyle} formatter={(v: number, _n, p: any) => [`${v.toFixed(1)}% · ${p.payload.endpoint_count} endpoints`, "Average"]} />
            <Bar dataKey="average_score" radius={[0, 4, 4, 0]} barSize={14}>
              {data?.map((d, i) => <Cell key={i} fill={colorFor(d.average_score, threshold)} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      )}
    </ChartCard>
  );
}

export function CategoryCompliance({ data, loading, threshold = 80 }: { data?: Record<string, number>; loading: boolean; threshold?: number }) {
  const rows = Object.entries(data ?? {}).map(([k, v]) => ({ category: CATEGORY_LABELS[k] ?? k, score: v }));
  return (
    <ChartCard title="Compliance by category" loading={loading}>
      {rows.length === 0 ? (
        <EmptyState title="No data yet" />
      ) : (
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ left: -20, right: 8, top: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
            <XAxis dataKey="category" tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }} interval={0} angle={-20} textAnchor="end" height={50} />
            <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <Tooltip {...tooltipStyle} formatter={(v: number) => [`${v.toFixed(1)}%`, "Average"]} />
            <Bar dataKey="score" radius={[4, 4, 0, 0]} barSize={28}>
              {rows.map((r, i) => <Cell key={i} fill={colorFor(r.score, threshold)} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      )}
    </ChartCard>
  );
}
