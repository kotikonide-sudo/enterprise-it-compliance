export * from "./endpoint";
export * from "./policy";
export * from "./alerts";
export * from "./user";

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface Message {
  message: string;
  detail?: Record<string, unknown>;
}

export interface DashboardSummary {
  endpoints: Record<"total" | "online" | "offline" | "maintenance" | "decommissioned" | "compliant" | "non_compliant", number>;
  average_compliance: number;
  compliance_threshold: number;
  security: Record<string, number>;
  alerts: Record<"critical" | "high" | "medium" | "low" | "total_open", number>;
  category_compliance: Record<string, number>;
  generated_at: string;
}

export interface TrendPoint {
  date: string;
  average_score: number;
  compliant: number;
  non_compliant: number;
}

export interface DepartmentCompliance {
  department_id: number | null;
  department_name: string;
  endpoint_count: number;
  average_score: number;
  compliant: number;
  non_compliant: number;
}

export interface Department {
  id: number;
  name: string;
  description?: string;
  manager_name?: string;
  manager_email?: string;
  parent_id?: number | null;
  is_active: boolean;
  endpoint_count: number;
}

export interface Group {
  id: number;
  name: string;
  description?: string;
  group_type: string;
  is_active: boolean;
  member_count: number;
  average_compliance: number;
  created_at?: string;
}

export interface Integration {
  id: number;
  name: string;
  integration_type: string;
  config: Record<string, unknown>;
  is_enabled: boolean;
  status: string;
  last_sync?: string;
  error_message?: string;
}

export interface AuditLog {
  id: number;
  timestamp: string;
  user_id?: number;
  username?: string;
  action: string;
  resource_type?: string;
  resource_id?: string;
  previous_value?: unknown;
  new_value?: unknown;
  result: string;
  source_ip?: string;
  user_agent?: string;
  details?: string;
}

export interface MaintenanceWindow {
  id: number;
  name: string;
  description?: string;
  target_group_id?: number | null;
  day_of_week?: number | null;
  start_time: string;
  end_time: string;
  allow_reboot: boolean;
  is_enabled: boolean;
}

export interface ScheduledReport {
  id: number;
  name: string;
  report_type: string;
  parameters: Record<string, unknown>;
  schedule_cron: string;
  output_format: "pdf" | "excel" | "csv";
  recipients: string[];
  is_enabled: boolean;
  last_run?: string;
  next_run?: string;
}
