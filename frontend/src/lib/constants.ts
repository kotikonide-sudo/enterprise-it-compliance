export const POLICY_CATEGORIES = [
  "usb", "windows_update", "security_patch", "antivirus", "firewall",
  "bitlocker", "software", "account_security", "screen_lock", "custom",
] as const;

export const ENFORCEMENT_MODES = ["monitor", "enforce", "audit"] as const;
export const DEPLOYMENT_STATUSES = ["draft", "testing", "pilot", "deployed", "retired"] as const;
export const SEVERITIES = ["critical", "high", "medium", "low"] as const;
export const ALERT_STATUSES = ["open", "acknowledged", "investigating", "resolved", "closed"] as const;
export const ENDPOINT_STATUSES = ["online", "offline", "maintenance", "decommissioned"] as const;
export const GROUP_TYPES = ["department", "pilot", "production", "custom"] as const;
export const INTEGRATION_TYPES = ["active_directory", "wsus", "defender", "intune", "email", "syslog", "custom"] as const;

export const CATEGORY_LABELS: Record<string, string> = {
  usb: "USB",
  windows_update: "Windows Update",
  security_patch: "Security Patches",
  antivirus: "Antivirus",
  firewall: "Firewall",
  bitlocker: "BitLocker",
  software: "Software",
  account_security: "Account Security",
  screen_lock: "Screen Lock",
  custom: "Custom",
};

export const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export const PAGE_SIZE = 25;
