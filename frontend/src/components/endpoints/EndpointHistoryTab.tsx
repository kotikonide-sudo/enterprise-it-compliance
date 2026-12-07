import { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartCard, CHART, tooltipStyle } from "@/components/common/ChartCard";
import { DataTable } from "@/components/common/DataTable";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { useGet } from "@/hooks/useApi";
import { formatDate, titleCase, toNumber } from "@/lib/utils";
import type { AgentCommand } from "@/types";

interface HistoryPoint { id: number; overall_score: string; recorded_at: string }

export function EndpointHistoryTab({ endpointId, threshold }: { endpointId: number; threshold: number }) {
  const [days, setDays] = useState(30);
  const { data: history, isLoading } = useGet<HistoryPoint[]>(`/endpoints/${endpointId}/history`, { days });
  const { data: commands, isLoading: cmdLoading } = useGet<AgentCommand[]>(`/endpoints/${endpointId}/commands`);
  const points = (history ?? []).map((h) => ({ t: formatDate(h.recorded_at, "MM-dd HH:mm"), score: toNumber(h.overall_score) }));

  return (
    <div className="space-y-4">
      <ChartCard
        title="Compliance history"
        loading={isLoading}
        action={
          <div className="flex gap-1 text-xs">
            {[7, 30, 90].map((d) => (
              <button key={d} onClick={() => setDays(d)} className={`rounded px-2 py-1 ${days === d ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`}>{d}d</button>
            ))}
          </div>
        }
      >
        {points.length === 0 ? <EmptyState title="No history in this period" /> : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ left: -20, right: 8, top: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
              <XAxis dataKey="t" tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }} minTickGap={30} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
              <Tooltip {...tooltipStyle} formatter={(v: number) => [`${v.toFixed(1)}%`, "Score"]} />
              <ReferenceLine y={threshold} stroke={CHART.warn} strokeDasharray="4 4" />
              <Line type="stepAfter" dataKey="score" stroke={CHART.primary} strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        )}
      </ChartCard>
      <Card>
        <CardHeader><CardTitle>Agent commands</CardTitle></CardHeader>
        <DataTable
          rows={commands}
          loading={cmdLoading}
          empty={<EmptyState title="No commands sent to this endpoint" />}
          columns={[
            { key: "command_type", header: "Command", render: (c) => titleCase(c.command_type) },
            { key: "status", header: "Status", render: (c) => <StatusBadge value={c.status} /> },
            { key: "created_at", header: "Queued", render: (c) => <span className="text-xs">{formatDate(c.created_at)}</span> },
            { key: "delivered_at", header: "Delivered", render: (c) => <span className="text-xs">{formatDate(c.delivered_at)}</span> },
            { key: "completed_at", header: "Completed", render: (c) => <span className="text-xs">{formatDate(c.completed_at)}</span> },
            { key: "result_message", header: "Result", className: "max-w-xs truncate text-xs text-muted-foreground" },
          ]}
        />
      </Card>
    </div>
  );
}
