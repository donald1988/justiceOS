export type User = {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  is_email_verified: boolean;
};

export type Organization = {
  id: string;
  name: string;
  slug: string;
  organization_type: "INDIVIDUAL" | "LAW_FIRM" | "LEGAL_DEPARTMENT" | "PUBLIC_DEFENDER" | "LEGAL_AID" | "OTHER";
  home_region: string;
  timezone: string;
};

export type Membership = {
  id: string;
  organization: Organization;
  role_key: string;
  role_name: string;
  is_active: boolean;
};

export type ProfessionalType = {
  id: string;
  code: string;
  display_name: string;
  category: string;
  description: string;
};

export type PracticeArea = {
  id: string;
  code: string;
  display_name: string;
};

export type Jurisdiction = {
  id: string;
  code: string;
  display_name: string;
  parent: string | null;
};

export type LegalProfessional = {
  id: string;
  professional_type: ProfessionalType;
  display_title: string;
  bio: string;
  years_of_experience: number | null;
  public_location: string;
  is_public_listed: boolean;
  default_jurisdiction: Jurisdiction | null;
  onboarding_completed: boolean;
  practice_areas: { practice_area: PracticeArea; is_primary: boolean }[];
};

export type Client = {
  id: string;
  display_name: string;
  primary_email: string;
  primary_phone: string;
  status: string;
  created_at: string;
};

export type Matter = {
  id: string;
  matter_number: string;
  title: string;
  client: string;
  matter_type: string;
  practice_area: string | null;
  court: string;
  judge: string;
  status: string;
  stage: string;
  priority: "LOW" | "MEDIUM" | "HIGH" | "URGENT";
  lead_lawyer: string;
  description: string;
  created_at: string;
};

export type DocumentVersion = {
  id: string;
  version_number: number;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  checksum_sha256: string;
  processing_status: "QUARANTINED" | "AVAILABLE" | "REJECTED";
  created_at: string;
};

export type MatterDocument = {
  id: string;
  matter: string;
  title: string;
  category: string;
  classification: string;
  status: string;
  latest_version: DocumentVersion | null;
  created_at: string;
};

export type AIOutputStatus = "GENERATED" | "NEEDS_REVIEW" | "APPROVED" | "REJECTED" | "SUPERSEDED";

export type SourceCitation = {
  id: string;
  search_chunk: string;
  excerpt_reference: string;
  created_at: string;
};

export type AIOutput = {
  id: string;
  matter: string;
  query: string;
  content: string;
  status: AIOutputStatus;
  citations: SourceCitation[];
  created_at: string;
  updated_at: string;
};

export type CourtEventType = "HEARING" | "TRIAL" | "DEPOSITION" | "MEDIATION" | "ARBITRATION" | "OTHER";
export type CourtEventStatus = "SCHEDULED" | "COMPLETED" | "CANCELLED" | "POSTPONED" | "ARCHIVED";

export type CourtEvent = {
  id: string;
  matter: string;
  event_type: CourtEventType;
  status: CourtEventStatus;
  scheduled_at: string;
  location: string;
  notes: string;
  readiness_percentage: number;
  created_at: string;
  updated_at: string;
};

export type CourtPreparationItemType = "DOCUMENT" | "EVIDENCE" | "WITNESS" | "TASK";

export type CourtPreparationItem = {
  id: string;
  item_type: CourtPreparationItemType;
  description: string;
  document: string | null;
  is_complete: boolean;
  created_at: string;
  updated_at: string;
};

export type DeadlineSource =
  | "MANUAL"
  | "COURT_ORDER"
  | "DOCUMENT_EXTRACTED"
  | "LEGAL_RULE_CALCULATED"
  | "AI_SUGGESTED";

export type Deadline = {
  id: string;
  matter: string;
  court_event: string | null;
  title: string;
  due_at: string;
  source: DeadlineSource;
  is_confirmed: boolean;
  created_at: string;
  updated_at: string;
};

export type PortalClient = {
  id: string;
  display_name: string;
};

export type PortalMatter = {
  id: string;
  matter_number: string;
  title: string;
  practice_area: string | null;
  status: string;
  stage: string;
  created_at: string;
};

export type PortalDocument = {
  id: string;
  matter: string;
  title: string;
  category: string;
  latest_version: DocumentVersion | null;
  created_at: string;
};

export type SubscriptionPlan = {
  code: string;
  name: string;
  description: string;
  price_cents: number;
  billing_interval: "MONTH" | "YEAR";
  seat_limit: number | null;
  matter_limit: number | null;
  sort_order: number;
};

export type OrganizationSubscription = {
  id: string;
  plan: SubscriptionPlan;
  status: "TRIALING" | "ACTIVE" | "PAST_DUE" | "CANCELED";
  seats_purchased: number;
  current_period_end: string | null;
  canceled_at: string | null;
  seats_used?: number;
};

export type MatterMessage = {
  id: string;
  author_name: string;
  author_is_client: boolean;
  body: string;
  created_at: string;
};

export type PublicProfessional = {
  id: string;
  organization_id: string;
  organization_name: string;
  professional_type_name: string;
  professional_type_code: string;
  jurisdiction_name: string | null;
  jurisdiction_code: string | null;
  display_title: string;
  bio: string;
  years_of_experience: number | null;
  public_location: string;
  practice_areas: string[];
};

export type DocumentTemplate = {
  id: string;
  title: string;
  category: string;
  description: string;
  practice_area_name: string | null;
  body_text: string;
  created_at: string;
};

export type DirectoryInquiry = {
  id: string;
  professional_name: string;
  name: string;
  email: string;
  phone: string;
  message: string;
  created_at: string;
  is_accepted: boolean;
  can_accept: boolean;
};

export type OrganizationRole = {
  id: string;
  key: string;
  name: string;
  description: string;
};

export type TeamMember = {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  role_id: string;
  role_name: string;
  joined_at: string;
};

export type NextBestActionPriority = "CRITICAL" | "HIGH" | "NORMAL";

export type NextBestAction = {
  priority: NextBestActionPriority;
  title: string;
  matter_id: string;
  matter_title: string;
  reason: string;
  source: string;
  recommended_action: string;
  requires_review: boolean;
};
