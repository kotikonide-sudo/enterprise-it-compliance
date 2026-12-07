import { useState } from "react";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { RemoteTable } from "@/components/common/RemoteTable";
import { SearchInput } from "@/components/common/SearchFilter";
import { Checkbox } from "@/components/ui/checkbox";
import { useDebounce } from "@/hooks/useDebounce";
import { formatBytes, formatDate } from "@/lib/utils";
import type { SoftwareItem } from "@/types";

export function EndpointSoftwareTab({ endpointId }: { endpointId: number }) {
  const [search, setSearch] = useState("");
  const [system, setSystem] = useState(false);
  const q = useDebounce(search);
  return (
    <Card>
      <CardHeader className="flex-wrap">
        <CardTitle>Installed software</CardTitle>
        <div className="flex items-center gap-3">
          <Checkbox label="Include system components" checked={system} onChange={(e) => setSystem(e.target.checked)} />
          <SearchInput value={search} onChange={setSearch} />
        </div>
      </CardHeader>
      <RemoteTable<SoftwareItem>
        path={`/endpoints/${endpointId}/software`}
        params={{ search: q, include_system: system }}
        columns={[
          { key: "name", header: "Name", className: "font-medium" },
          { key: "version", header: "Version", className: "text-xs" },
          { key: "publisher", header: "Publisher", className: "text-xs" },
          { key: "install_date", header: "Installed", render: (s) => <span className="text-xs">{formatDate(s.install_date, "yyyy-MM-dd")}</span> },
          { key: "size_bytes", header: "Size", render: (s) => <span className="text-xs">{formatBytes(s.size_bytes)}</span> },
        ]}
      />
    </Card>
  );
}
