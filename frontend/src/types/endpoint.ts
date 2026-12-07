export interface Endpoint {
  id: number;
  computer_name: string;
  asset_tag?: string;
  serial_number?: string;
  manufacturer?: string;
  model?: string;
  operating_system?: string;
  windows_edition?: string;
  windows_build?: string;
  ip_address?: string;
  mac_address?: string;
  domain_name?: string;
  logged_in_user?: string;
  department_id?: number | null;
  department?: { id: number; name: string } | null;
  location?: string;
  last_checkin?: string;
  agent_version?: string;
  agent_id?: string;
  status: "online" | "offline" | "maintenance" | "decommissioned";
  compliance_score: string | number;
  is_registered: boolean;
  registration_date?: string;
}

export interface EndpointSummary {
  endpoint: Endpoint;
  antivirus: Record<string, any> | null;
  firewall: Record<string, any> | null;
  security: Record<string, any> | null;
  groups: { id: number; name: string; group_type: string }[];
  pending_updates: number;
  missing_patches: number;
  open_alerts: number;
  category_scores: Record<string, number | null>;
}

export interface EndpointStats {
  total: number;
  online: number;
  offline: number;
  maintenance: number;
  decommissioned: number;
  compliant: number;
  non_compliant: number;
  average_score: number;
}

export interface UpdateItem {
  id: number;
  endpoint_id: number;
  computer_name?: string;
  update_id: string;
  title?: string;
  kb_article?: string;
  classification: string;
  severity: string;
  status: string;
  install_date?: string;
  failure_reason?: string;
  detected_at?: string;
}

export interface SoftwareItem {
  id: number;
  endpoint_id: number;
  computer_name?: string;
  name: string;
  version?: string;
  publisher?: string;
  install_date?: string;
  size_bytes?: number;
}

export interface USBEvent {
  id: number;
  endpoint_id: number;
  computer_name?: string;
  device_id?: string;
  device_name?: string;
  device_type: string;
  manufacturer?: string;
  serial_number?: string;
  vendor_id?: string;
  product_id?: string;
  action: string;
  is_authorized: boolean;
  user_name?: string;
  event_time: string;
}

export interface AgentCommand {
  id: number;
  command_type: string;
  parameters: Record<string, unknown>;
  status: string;
  result_message?: string;
  created_at: string;
  delivered_at?: string;
  completed_at?: string;
}
