import { Table, TBody, TD, TH, THead } from "@/components/ui/table";
import { titleCase } from "@/lib/utils";
import type { Permissions } from "@/types";

type Level = "none" | "read" | "write";

function levelOf(perms: Permissions, resource: string): Level {
  if (perms.all) return "write";
  const p = perms[resource];
  if (p === true) return "write";
  if (typeof p === "object") return p.write ? "write" : p.read ? "read" : "none";
  return "none";
}

function withLevel(perms: Permissions, resource: string, level: Level): Permissions {
  const next = { ...perms };
  if (level === "none") delete next[resource];
  else if (level === "write") next[resource] = true;
  else next[resource] = { read: true };
  return next;
}

export function PermissionMatrix({ resources, value, onChange, readOnly }: { resources: string[]; value: Permissions; onChange: (p: Permissions) => void; readOnly?: boolean }) {
  if (value.all) return <p className="text-sm text-muted-foreground">This role has full access to everything.</p>;
  return (
    <Table>
      <THead><tr><TH>Area</TH>{(["none", "read", "write"] as Level[]).map((l) => <TH key={l} className="text-center">{l === "none" ? "No access" : l === "read" ? "Read" : "Read & write"}</TH>)}</tr></THead>
      <TBody>
        {resources.map((r) => {
          const current = levelOf(value, r);
          return (
            <tr key={r}>
              <TD className="font-medium">{titleCase(r)}</TD>
              {(["none", "read", "write"] as Level[]).map((l) => (
                <TD key={l} className="text-center">
                  <input type="radio" name={`perm-${r}`} aria-label={`${r} ${l}`} checked={current === l} disabled={readOnly} onChange={() => onChange(withLevel(value, r, l))} />
                </TD>
              ))}
            </tr>
          );
        })}
      </TBody>
    </Table>
  );
}
