import { useGet } from "./useApi";
import type { Paginated, Policy, PolicyDetail, PolicyResult } from "@/types";

export const usePolicies = (params: Record<string, unknown>) => useGet<Paginated<Policy>>("/policies", params);
export const usePolicy = (id?: number) => useGet<PolicyDetail>(id ? `/policies/${id}` : null);
export const usePolicyTemplates = () => useGet<Record<string, Record<string, unknown>>>("/policies/templates", undefined, { staleTime: Infinity });
export const useViolations = (params: Record<string, unknown>) => useGet<Paginated<PolicyResult>>("/policies/violations", params);
