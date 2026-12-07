import { Check } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useSend } from "@/hooks/useApi";
import { cn, titleCase } from "@/lib/utils";
import type { PolicyDetail } from "@/types";

const STAGES = ["draft", "testing", "pilot", "deployed"] as const;
const NEXT: Record<string, { to: string; label: string }[]> = {
  draft: [{ to: "testing", label: "Start testing" }, { to: "pilot", label: "Start pilot" }],
  testing: [{ to: "pilot", label: "Promote to pilot" }, { to: "draft", label: "Back to draft" }],
  pilot: [{ to: "deployed", label: "Deploy to all targets" }, { to: "testing", label: "Back to testing" }],
  deployed: [{ to: "pilot", label: "Roll back to pilot" }],
  retired: [{ to: "draft", label: "Reopen as draft" }],
};

export function PolicyDeployment({ policy, canWrite }: { policy: PolicyDetail; canWrite: boolean }) {
  const deploy = useSend<{ deployment_status: string }>("post", `/policies/${policy.id}/deploy`, {
    invalidate: ["/policies"],
    success: (p: PolicyDetail) => `Policy is now ${p.deployment_status}`,
  });
  const current = policy.deployment_status;
  const idx = STAGES.indexOf(current as (typeof STAGES)[number]);

  return (
    <Card>
      <CardHeader><CardTitle>Rollout</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        <ol className="flex items-center">
          {STAGES.map((s, i) => (
            <li key={s} className="flex flex-1 items-center last:flex-none">
              <div className="flex flex-col items-center gap-1">
                <span className={cn(
                  "flex h-7 w-7 items-center justify-center rounded-full border-2 text-xs font-semibold",
                  current === "retired" ? "border-muted text-muted-foreground"
                  : i < idx ? "border-emerald-500 bg-emerald-500 text-white"
                  : i === idx ? "border-primary bg-primary text-primary-foreground"
                  : "border-muted text-muted-foreground",
                )}>
                  {i < idx && current !== "retired" ? <Check className="h-4 w-4" /> : i + 1}
                </span>
                <span className="text-xs">{titleCase(s)}</span>
              </div>
              {i < STAGES.length - 1 && <div className={cn("mx-1 mb-5 h-0.5 flex-1", i < idx ? "bg-emerald-500" : "bg-muted")} />}
            </li>
          ))}
        </ol>
        {current === "retired" && <p className="text-sm text-muted-foreground">This policy is retired and no longer sent to agents.</p>}
        {canWrite && (
          <div className="flex flex-wrap gap-2">
            {(NEXT[current] ?? []).map((n) => (
              <Button key={n.to} size="sm" variant={n.to === "deployed" ? "default" : "outline"} loading={deploy.isPending && deploy.variables?.deployment_status === n.to} onClick={() => deploy.mutate({ deployment_status: n.to })}>
                {n.label}
              </Button>
            ))}
            {current !== "retired" && (
              <Button size="sm" variant="ghost" className="text-red-600" onClick={() => deploy.mutate({ deployment_status: "retired" })}>Retire</Button>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
