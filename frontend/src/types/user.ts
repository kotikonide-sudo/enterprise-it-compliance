export type Permissions = Record<string, boolean | Record<string, boolean>>;

export interface Role {
  id: number;
  name: string;
  description?: string;
  permissions: Permissions;
  is_system_role: boolean;
}

export interface User {
  id: number;
  username: string;
  email: string;
  full_name: string;
  role_id: number;
  role?: Role;
  is_active: boolean;
  mfa_enabled: boolean;
  last_login?: string;
  locked_until?: string;
  created_at?: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}
