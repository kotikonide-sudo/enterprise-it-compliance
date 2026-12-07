import { useGet } from "./useApi";
import type { Alert, AlertDetail, AlertOverview, Paginated } from "@/types";

export const useAlerts = (params: Record<string, unknown>) => useGet<Paginated<Alert>>("/alerts", params, { refetchInterval: 60_000 });
export const useAlert = (id?: number | null) => useGet<AlertDetail>(id ? `/alerts/${id}` : null);
export const useAlertOverview = () => useGet<AlertOverview>("/alerts/overview", undefined, { refetchInterval: 60_000 });
