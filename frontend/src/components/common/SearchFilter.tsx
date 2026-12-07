import { Search } from "lucide-react";
import type { ReactNode } from "react";
import { Input } from "@/components/ui/input";
import { Select, type Option } from "@/components/ui/select";

export function SearchInput({ value, onChange, placeholder = "Search…" }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  return (
    <div className="relative w-full sm:w-64">
      <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
      <Input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} className="pl-8" aria-label="Search" />
    </div>
  );
}

export function FilterSelect({ value, onChange, options, placeholder }: { value: string; onChange: (v: string) => void; options: Option[]; placeholder: string }) {
  return <Select value={value} onChange={(e) => onChange(e.target.value)} options={options} placeholder={placeholder} className="w-full sm:w-44" aria-label={placeholder} />;
}

export function FilterBar({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-col gap-2 border-b p-3 sm:flex-row sm:flex-wrap sm:items-center">
      {children}
      {actions && <div className="flex flex-wrap gap-2 sm:ml-auto">{actions}</div>}
    </div>
  );
}

export const toOptions = (values: readonly string[], label: (v: string) => string = (v) => v.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())): Option[] =>
  values.map((v) => ({ value: v, label: label(v) }));
