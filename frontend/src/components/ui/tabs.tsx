import { cn } from "@/lib/utils";

export interface TabDef {
  value: string;
  label: string;
  count?: number;
}

export function Tabs({ tabs, value, onChange, className }: { tabs: TabDef[]; value: string; onChange: (v: string) => void; className?: string }) {
  return (
    <div className={cn("flex gap-1 overflow-x-auto border-b", className)} role="tablist">
      {tabs.map((t) => (
        <button
          key={t.value}
          role="tab"
          aria-selected={value === t.value}
          onClick={() => onChange(t.value)}
          className={cn(
            "-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium transition-colors",
            value === t.value ? "border-primary text-primary" : "border-transparent text-muted-foreground hover:text-foreground",
          )}
        >
          {t.label}
          {t.count !== undefined && <span className="ml-1.5 rounded-full bg-muted px-1.5 text-xs">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}
