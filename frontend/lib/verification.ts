/** Lawyer verification: shapes returned by /api/v1/verification/. */

export type LawyerStatus = "PENDING" | "UNDER_REVIEW" | "VERIFIED" | "SUSPENDED" | "REJECTED";
export type StepKey = "email" | "mfa" | "identity" | "licence" | "review";
export type StepState = "done" | "pending" | "action" | "problem";

export type VerificationStep = { key: StepKey; state: StepState; reason: string; due: string | null };

export type RegisterRule = {
  jurisdiction_code: string | null;
  registry_name: string;
  registry_url: string;
  identifier_label: string;
  identifier_example: string;
  requires_selfie: boolean;
  requires_good_standing: boolean;
  recheck_every_days: number;
  notes: string;
};

export type EvidenceFile = {
  id: string;
  kind: string;
  filename: string;
  content_type: string;
  size: number;
  created_at: string;
  purged: boolean;
};

export type LicenceCheck = {
  id: string;
  method: string;
  outcome: "CONFIRMED" | "NOT_FOUND" | "MISMATCH";
  practicing_status: string;
  name_matches: boolean;
  authority: string;
  source_reference: string;
  checked_at: string;
  checked_by?: string;
  disciplinary_notes?: string;
};

export type Licence = {
  id: string;
  credential_type: string;
  jurisdiction_code: string | null;
  jurisdiction_label: string;
  issuing_authority: string;
  identifier: string;
  expires_at: string | null;
  status: "PENDING" | "VERIFIED" | "REJECTED" | "SUSPENDED";
  practicing_status: string;
  last_checked_at: string | null;
  next_check_due: string | null;
  review_note: string;
  rule: RegisterRule | null;
  files: EvidenceFile[];
  checks: LicenceCheck[];
};

export type IdentitySummary = {
  id: string;
  status: "SUBMITTED" | "VERIFIED" | "REJECTED" | "EXPIRED";
  document_type: string;
  issuing_country: string;
  document_expires_at: string | null;
  submitted_at: string;
  reviewed_at: string | null;
  review_note: string;
  selfie_required: boolean;
  // Staff only:
  legal_first_name?: string;
  legal_last_name?: string;
  date_of_birth?: string;
  document_number_last4?: string;
  check_document_authentic?: boolean;
  check_name_matches?: boolean;
  check_selfie_matches?: boolean;
  evidence_purged_at?: string | null;
  files?: EvidenceFile[];
};

export type VerificationFlag = {
  id: string;
  kind: string;
  severity: "WARNING" | "BLOCKING";
  credential_id: string | null;
  created_at: string;
  resolved_at: string | null;
  detail?: string;
  resolution_note?: string;
};

export type FirmFiling = {
  id: string;
  organization_id: string;
  organization_name: string;
  status: "SUBMITTED" | "VERIFIED" | "REJECTED";
  legal_name: string;
  registration_number: string;
  registry_name: string;
  country: string;
  registered_address: string;
  website: string;
  representative_name: string;
  representative_title: string;
  submitted_at: string;
  reviewed_at: string | null;
  review_note: string;
  next_check_due: string | null;
  files: EvidenceFile[];
  representative_email?: string;
  attested_at?: string;
  attested_ip?: string | null;
  check_registration_confirmed?: boolean;
  check_address_confirmed?: boolean;
  check_representative_authorized?: boolean;
};

export type Dossier = {
  profile_id: string;
  name: string;
  email: string | null;
  organization: { id: string; name: string };
  status: LawyerStatus;
  computed_status: LawyerStatus;
  verified_since: string | null;
  grace_until: string | null;
  steps: VerificationStep[];
  mfa_required: boolean;
  identity: IdentitySummary | null;
  selfie_required: boolean;
  licences: Licence[];
  flags: VerificationFlag[];
  firm?: FirmFiling | null;
};

export type MyVerification = {
  profile: Dossier | null;
  firm: { can_manage: boolean; is_firm: boolean; latest: FirmFiling | null; status: string | null };
};

export type QueueLicence = {
  credential_id: string;
  profile_id: string;
  user_id: string;
  name: string;
  organization: string;
  jurisdiction_label: string;
  identifier: string;
  next_check_due: string | null;
  created_at: string;
};

export type StaffQueue = {
  counts: Record<LawyerStatus, number>;
  identities: { identity_id: string; user_id: string; name: string; profile_ids: string[]; submitted_at: string }[];
  licences: QueueLicence[];
  rechecks: QueueLicence[];
  firms: FirmFiling[];
  flags: (VerificationFlag & { user_id: string; name: string; profile_ids: string[] })[];
};

export const DOCUMENT_TYPES = ["PASSPORT", "NATIONAL_ID", "DRIVERS_LICENSE", "RESIDENCE_PERMIT"] as const;
export const LICENCE_DOCUMENT_KINDS = [
  "ADMISSION_CERTIFICATE",
  "GOOD_STANDING",
  "PRACTICE_CERTIFICATE",
  "OTHER",
] as const;
export const PRACTICING_STATUSES = [
  "ACTIVE",
  "RESTRICTED",
  "INACTIVE",
  "SUSPENDED",
  "STRUCK_OFF",
  "UNKNOWN",
] as const;

export function statusTone(status: string | null | undefined): "ok" | "warn" | "danger" | "" {
  if (status === "VERIFIED") return "ok";
  if (status === "SUSPENDED" || status === "REJECTED") return "danger";
  if (status === "UNDER_REVIEW" || status === "SUBMITTED" || status === "PENDING") return "warn";
  return "";
}
