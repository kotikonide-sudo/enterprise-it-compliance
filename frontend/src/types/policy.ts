export interface Policy {
  id: number;
  policy_id: string;
  name: string;
  category: string;
  description?: string;
  settings: Record<string, unknown>;
  compliance_rules: Record<string, unknown>;
  priority: number;
  enforcement_mode: "monitor" | "enforce" | "audit";
  version: number;
  is_enabled: boolean;
  deployment_status: "draft" | "testing" | "pilot" | "deployed" | "retired";
  created_at?: string;
  updated_at?: string;
}

export interface PolicyAssignment {
  id: number;
  policy_id: number;
  target_type: "endpoint" | "group" | "department" | "all";
  target_id?: number | null;
  target_name?: string;
  is_exclusion: boolean;
  assigned_at?: string;
}

export interface PolicyDetail extends Policy {
  assignments: PolicyAssignment[];
  compliant_count: number;
  non_compliant_count: number;
  target_endpoint_count: number;
}

export interface PolicyResult {
  id: number;
  policy_id: number;
  endpoint_id: number;
  computer_name?: string;
  policy_name?: string;
  category?: string;
  is_compliant: boolean;
  compliance_details?: Record<string, unknown>;
  checked_at?: string;
  enforcement_status: string;
  enforcement_message?: string;
}

export interface PolicyException {
  id: number;
  policy_id: number;
  endpoint_id: number;
  reason: string;
  status: string;
  expires_at?: string;
  created_at?: string;
}
