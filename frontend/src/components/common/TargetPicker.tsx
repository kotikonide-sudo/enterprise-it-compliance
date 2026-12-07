import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/label";
import { useGroups } from "@/hooks/useEndpoints";

/** Choose which endpoints a deployment goes to: the current selection or a group. */
export function TargetPicker({ selectedCount, groupId, onGroupChange }: { selectedCount: number; groupId: string; onGroupChange: (v: string) => void }) {
  const { data: groups } = useGroups();
  return (
    <Field label="Deploy to" hint={groupId ? "All members of the group." : selectedCount ? `${selectedCount} selected endpoint(s).` : "Pick a group."}>
      <Select
        value={groupId}
        onChange={(e) => onGroupChange(e.target.value)}
        options={(groups ?? []).map((g) => ({ value: g.id, label: `Group: ${g.name} (${g.member_count})` }))}
        placeholder={selectedCount ? `Selected endpoints (${selectedCount})` : "Select a group…"}
      />
    </Field>
  );
}
