import { keepPreviousData, useMutation, useQuery, useQueryClient, type UseQueryOptions } from "@tanstack/react-query";
import { api, cleanParams, errorMessage } from "@/lib/api";
import { useToast } from "@/components/ui/toast";

/** GET helper. The query key is [path, params], so invalidating by path prefix refreshes every variant. */
export function useGet<T>(path: string | null, params?: Record<string, unknown>, options?: Partial<UseQueryOptions<T>>) {
  return useQuery<T>({
    queryKey: [path, params ?? {}],
    queryFn: async () => (await api.get<T>(path!, { params: params ? cleanParams(params) : undefined })).data,
    enabled: !!path,
    placeholderData: keepPreviousData,
    ...options,
  });
}

type Method = "post" | "put" | "patch" | "delete";

/**
 * Mutation helper that toasts and invalidates. `invalidate` lists path prefixes whose queries
 * should refetch (e.g. ["/endpoints"] refreshes the list and every detail tab).
 */
export function useSend<TBody = unknown, TRes = any>(
  method: Method,
  path: string | ((body: TBody) => string),
  opts: { invalidate?: string[]; success?: string | ((res: TRes) => string); onSuccess?: (res: TRes) => void } = {},
) {
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation<TRes, unknown, TBody>({
    mutationFn: async (body: TBody) => {
      const url = typeof path === "function" ? path(body) : path;
      const res = method === "delete" ? await api.delete(url, { data: body }) : await api[method](url, body);
      return res.data;
    },
    onSuccess: (res) => {
      for (const prefix of opts.invalidate ?? []) {
        qc.invalidateQueries({ predicate: (q) => typeof q.queryKey[0] === "string" && (q.queryKey[0] as string).startsWith(prefix) });
      }
      const msg = typeof opts.success === "function" ? opts.success(res) : opts.success ?? (res as any)?.message;
      if (msg) toast.success(msg);
      opts.onSuccess?.(res);
    },
    onError: (err) => toast.error("Request failed", errorMessage(err)),
  });
}
