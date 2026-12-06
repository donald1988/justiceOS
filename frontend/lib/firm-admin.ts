// Firm administration types (backend: apps/organizations/firm_admin.py).

export type AdminCapabilities = {
  manage_members: boolean;
  assign_roles: boolean;
  manage_security: boolean;
  view_audit: boolean;
  manage_billing: boolean;
};

export type AdminOverview = {
  organization: { id: string; name: string };
  seats: { used: number; pending_invitations: number; limit: number | null; plan_name: string };
  require_mfa: boolean;
  capabilities: AdminCapabilities;
  is_owner: boolean;
  my_permissions: string[];
  i_have_mfa: boolean;
};

export type AdminMember = {
  id: string;
  user_id: string;
  name: string;
  email: string;
  role: { id: string; name: string; key: string };
  is_active: boolean;
  is_me: boolean;
  joined_at: string;
  deactivated_at: string | null;
  last_login: string | null;
  has_mfa: boolean;
  active_sessions: number;
  open_matters: number;
};

export type AdminRole = {
  id: string;
  key: string;
  name: string;
  description: string;
  is_system: boolean;
  is_owner: boolean;
  permissions: string[];
  members: number;
};

export type PermissionGroup = { key: string; permissions: { code: string; description: string }[] };
export type RolePreset = { key: string; name: string; description: string; permissions: string[] };

export type AdminInvitation = {
  id: string;
  email: string;
  role: { id: string; name: string };
  invited_by: string;
  created_at: string;
  expires_at: string;
  is_expired: boolean;
};

export type ComplianceReport = {
  expiry_warning_days: number;
  require_mfa: boolean;
  people: {
    membership_id: string;
    name: string;
    role: string;
    profession: string;
    has_mfa: boolean;
    licence: "valid" | "expiring" | "expired" | "pending" | "missing";
    credentials: {
      type: string;
      jurisdiction: string;
      identifier: string;
      expires_at: string | null;
      state: string;
    }[];
    open_matters: number;
  }[];
  ethical_walls: {
    id: string;
    matter: string;
    matter_id: string;
    reason: string;
    created_at: string;
    screened: string[];
  }[];
};

export type AuditEvent = {
  id: string;
  timestamp: string;
  actor_name: string;
  ip_address: string | null;
  action: string;
  resource_type: string;
  success: boolean;
};

/** Default role for a newcomer: Attorney if the firm has it, else the least-privileged
 * non-owner role. Never Firm Owner: that must be a deliberate choice. */
export function defaultRoleId(roles: AdminRole[]): string {
  const candidates = roles.filter((role) => !role.is_owner);
  const attorney = candidates.find((role) => role.key === "attorney");
  if (attorney) return attorney.id;
  return [...candidates].sort((a, b) => a.permissions.length - b.permissions.length)[0]?.id ?? "";
}

/** A strong, readable temporary password for an admin to hand over in person. */
export function generateTemporaryPassword(): string {
  const alphabet = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789";
  const values = new Uint32Array(16);
  crypto.getRandomValues(values);
  const raw = Array.from(values, (value) => alphabet[value % alphabet.length]).join("");
  return `${raw.slice(0, 4)}-${raw.slice(4, 8)}-${raw.slice(8, 12)}-${raw.slice(12)}`;
}
