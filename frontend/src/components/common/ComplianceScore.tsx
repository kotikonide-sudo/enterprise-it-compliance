import { cn, scoreBg, scoreColor, toNumber } from "@/lib/utils";

export function ComplianceScore({ score, threshold = 80, showBar = true }: { score: number | string | null | undefined; threshold?: number; showBar?: boolean }) {
  if (score === null || score === undefined) return <span className="text-muted-foreground">n/a</span>;
  const v = toNumber(score);
  return (
    <div className="flex min-w-[90px] items-center gap-2">
      <span className={cn("w-10 text-right font-semibold tabular-nums", scoreColor(v, threshold))}>{v.toFixed(0)}%</span>
      {showBar && (
        <div className="h-1.5 flex-1 rounded-full bg-muted">
          <div className={cn("h-full rounded-full", scoreBg(v, threshold))} style={{ width: `${Math.min(100, v)}%` }} />
        </div>
      )}
    </div>
  );
}

export function ScoreRing({ score, threshold = 80, size = 112 }: { score: number; threshold?: number; size?: number }) {
  const r = (size - 12) / 2;
  const c = 2 * Math.PI * r;
  const offset = c - (Math.min(100, score) / 100) * c;
  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} strokeWidth={10} className="fill-none stroke-muted" />
        <circle
          cx={size / 2} cy={size / 2} r={r} strokeWidth={10} strokeLinecap="round" strokeDasharray={c} strokeDashoffset={offset}
          className={cn("fill-none transition-all", score >= threshold ? "stroke-emerald-500" : score >= threshold - 20 ? "stroke-amber-500" : "stroke-red-500")}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className={cn("text-2xl font-bold tabular-nums", scoreColor(score, threshold))}>{score.toFixed(0)}%</span>
        <span className="text-[10px] uppercase tracking-wide text-muted-foreground">compliance</span>
      </div>
    </div>
  );
}
