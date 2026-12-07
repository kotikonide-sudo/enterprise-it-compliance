// Tokens live in sessionStorage: cleared when the tab closes, not shared across tabs.
const ACCESS = "itc.access";
const REFRESH = "itc.refresh";

function safe<T>(fn: () => T, fallback: T): T {
  try {
    return fn();
  } catch {
    return fallback;
  }
}

export const tokenStore = {
  get access() {
    return safe(() => sessionStorage.getItem(ACCESS), null);
  },
  get refresh() {
    return safe(() => sessionStorage.getItem(REFRESH), null);
  },
  set(access: string, refresh: string) {
    safe(() => {
      sessionStorage.setItem(ACCESS, access);
      sessionStorage.setItem(REFRESH, refresh);
    }, undefined);
  },
  clear() {
    safe(() => {
      sessionStorage.removeItem(ACCESS);
      sessionStorage.removeItem(REFRESH);
    }, undefined);
  },
};

type Permissions = Record<string, boolean | Record<string, boolean>>;

export function hasPermission(permissions: Permissions | undefined, resource: string, action: "read" | "write" = "read") {
  if (!permissions) return false;
  if (permissions.all) return true;
  const p = permissions[resource];
  if (p === true) return true;
  return typeof p === "object" && !!p[action];
}
