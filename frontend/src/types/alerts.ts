export interface Alert {
  id: number;
  alert_type: string;
  severity: "critical" | "high" | "medium" | "low";
  title: string;
  description?: string;
  endpoint_id?: number;
  computer_name?: string;
  policy_id?: number;
  status: "open" | "acknowledged" | "investigating" | "resolved" | "closed";
  assigned_to?: number;
  assignee_name?: string;
  acknowledged_at?: string;
  resolved_at?: string;
  resolution_notes?: string;
  is_muted: boolean;
  created_at: string;
  updated_at?: string;
}

export interface AlertNote {
  id: number;
  alert_id: number;
  user_id: number;
  username?: string;
  note: string;
  created_at: string;
}

export interface AlertDetail extends Alert {
  notes: AlertNote[];
}

export interface AlertOverview {
  open: number;
  acknowledged: number;
  investigating: number;
  resolved_7d: number;
  by_severity: Record<string, number>;
  by_type: Record<string, number>;
}

export interface EscalationRule {
  severity: "critical" | "high" | "medium" | "low";
  unacknowledged_minutes: number;
  notify_emails: string[];
  escalate_to_user_id?: number | null;
}
