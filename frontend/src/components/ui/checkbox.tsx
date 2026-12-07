import type { InputHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export function Checkbox({ className, label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label?: string }) {
  const box = <input type="checkbox" className={cn("h-4 w-4 rounded border accent-[hsl(var(--primary))]", className)} {...props} />;
  if (!label) return box;
  return (
    <label className="inline-flex cursor-pointer items-center gap-2 text-sm">
      {box}
      {label}
    </label>
  );
}
