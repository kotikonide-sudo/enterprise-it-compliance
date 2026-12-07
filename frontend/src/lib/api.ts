import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import { tokenStore } from "./auth";

export const api = axios.create({ baseURL: "/api", timeout: 60_000 });

api.interceptors.request.use((config) => {
  const token = tokenStore.access;
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// One refresh in flight at a time; concurrent 401s wait for it
let refreshing: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const refresh = tokenStore.refresh;
  if (!refresh) return null;
  try {
    const { data } = await axios.post("/api/auth/refresh", { refresh_token: refresh });
    tokenStore.set(data.access_token, data.refresh_token);
    return data.access_token;
  } catch {
    return null;
  }
}

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined;
    const isAuthCall = original?.url?.startsWith("/auth/login") || original?.url?.startsWith("/auth/refresh");
    if (error.response?.status === 401 && original && !original._retried && !isAuthCall) {
      original._retried = true;
      refreshing ??= refreshAccessToken().finally(() => (refreshing = null));
      const token = await refreshing;
      if (token) {
        original.headers.Authorization = `Bearer ${token}`;
        return api(original);
      }
      tokenStore.clear();
      window.dispatchEvent(new Event("auth:logout"));
    }
    return Promise.reject(error);
  },
);

export function errorMessage(err: unknown): string {
  const e = err as AxiosError<{ detail?: unknown; errors?: { field: string; message: string }[] }>;
  const data = e?.response?.data;
  if (data?.errors?.length) return data.errors.map((x) => `${x.field}: ${x.message}`).join("; ");
  if (typeof data?.detail === "string") return data.detail;
  if (e?.message) return e.message;
  return "Something went wrong";
}

export async function download(path: string, params?: Record<string, unknown>) {
  const res = await api.get(path, { params, responseType: "blob" });
  const disposition = res.headers["content-disposition"] as string | undefined;
  const filename = disposition?.match(/filename="?([^"]+)"?/)?.[1] ?? "download";
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function cleanParams<T extends Record<string, unknown>>(p: T): Partial<T> {
  return Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "" && v !== undefined && v !== null)) as Partial<T>;
}
