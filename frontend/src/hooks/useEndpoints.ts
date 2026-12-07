import { useGet } from "./useApi";
import type { Department, Endpoint, EndpointStats, EndpointSummary, Group, Paginated } from "@/types";

export const useEndpoints = (params: Record<string, unknown>) => useGet<Paginated<Endpoint>>("/endpoints", params);
export const useEndpointStats = () => useGet<EndpointStats>("/endpoints/stats");
export const useEndpoint = (id?: number) => useGet<Endpoint>(id ? `/endpoints/${id}` : null);
export const useEndpointSummary = (id?: number) => useGet<EndpointSummary>(id ? `/endpoints/${id}/summary` : null);
export const useDepartments = () => useGet<Department[]>("/departments", undefined, { staleTime: 60_000 });
export const useGroups = () => useGet<Group[]>("/groups", undefined, { staleTime: 30_000 });
