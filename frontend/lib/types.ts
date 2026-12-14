export type PlatformRole = "superuser" | "verification_reviewer" | "platform_auditor";

export type User = {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  is_email_verified: boolean;
  must_change_password?: boolean;
  is_staff?: boolean;
  /** superuser, verification_reviewer, platform_auditor: JusticeOS team roles. */
  platform_roles?: PlatformRole[];
};

export type UserProfile = {
  display_name: string;
  country: string | null;
  language: string;
  direction: "ltr" | "rtl";
  locale: string;
  timezone: string;
  search_preferences?: Record<string, unknown>;
};

export type LaunchStatus = "AVAILABLE" | "BETA" | "WAITLIST";

export type CountryRegion = "AFRICA" | "AMERICAS" | "ASIA_PACIFIC" | "EUROPE" | "MIDDLE_EAST";

export type Country = {
  code: string;
  english_name: string;
  native_name: string;
  region: CountryRegion;
  legal_system: { code: string; display_name: string };
  default_language: string;
  official_languages: string[];
  currency_code: string;
  calling_code: string;
  default_timezone: string;
  data_region: string;
  launch_status: LaunchStatus;
  allows_workspaces: boolean;
  supranational_bodies: string[];
  professional_title: string;
  bar_authority: string;
  /** Division levels the search UI shows before the city ([] = direct city search). */
  search_levels: string[];
  /** Full internal administrative tree, outermost first. */
  division_levels: string[];
};

export type Division = {
  id: string;
  code: string;
  level: string;
  name: string;
  parent_id: string | null;
};

export type CityPathItem = { id: string; code: string; level: string; name: string };

export type City = {
  id: string;
  country: string;
  name: string;
  division_id: string | null;
  path: CityPathItem[];
  population: number | null;
};

export type CityRef = { id: string; name: string; country: string; path: CityPathItem[] };

export type Office = {
  id: string;
  name: string;
  city: CityRef | null;
  address: string;
  postal_code: string;
  phone: string;
  is_primary: boolean;
  offers_in_person: boolean;
  is_public?: boolean;
};

export type ServiceArea = {
  id: string;
  country: string;
  division: { id: string; code: string; level: string; name: string } | null;
  city: CityRef | null;
  remote: boolean;
};

export type Firm = {
  id: string;
  name: string;
  organization_type: string;
  country: string | null;
  public_description: string;
  website: string;
  offices: Office[];
  team_count: number;
  practice_areas: string[];
  languages: string[];
  verified_professionals: number;
  accepts_online_booking: boolean;
};

export type Language = {
  code: string;
  english_name: string;
  native_name: string;
  direction: "ltr" | "rtl";
  is_ui_available: boolean;
};

export type Organization = {
  id: string;
  name: string;
  slug: string;
  organization_type: "INDIVIDUAL" | "LAW_FIRM" | "LEGAL_DEPARTMENT" | "PUBLIC_DEFENDER" | "LEGAL_AID" | "OTHER";
  home_region: string;
  timezone: string;
  country: string | null;
  country_launch_status: LaunchStatus | null;
  default_language: string | null;
  working_languages: string[];
  currency_code: string;
  require_mfa?: boolean;
};

export type Membership = {
  id: string;
  organization: Organization;
  role_key: string;
  role_name: string;
  is_active: boolean;
  /** The firm requires 2FA and this member has not set it up yet. */
  mfa_required?: boolean;
  /** Effective permission codes: decide which workspace sections this member sees. */
  permissions?: string[];
};

export type ProfessionalType = {
  id: string;
  code: string;
  display_name: string;
  category: string;
  description: string;
  is_country_specific: boolean;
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
  country: string | null;
  level: "SUPRANATIONAL" | "NATIONAL" | "FEDERAL" | "STATE" | "LOCAL";
};

export type LegalProfessional = {
  id: string;
  professional_type: ProfessionalType;
  display_title: string;
  bio: string;
  years_of_experience: number | null;
  public_location: string;
  city: CityRef | null;
  offices?: string[];
  is_public_listed: boolean;
  default_jurisdiction: Jurisdiction | null;
  preferred_language: string;
  spoken_languages: string[];
  onboarding_completed: boolean;
  practice_areas: { practice_area: PracticeArea; is_primary: boolean }[];
};

export type Client = {
  id: string;
  display_name: string;
  primary_email: string;
  primary_phone: string;
  country: string | null;
  preferred_language: string | null;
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
  firm_practice_area: string | null;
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

export type LegalSourceSummary = {
  id: string;
  title: string;
  citation: string;
  source_type: "CONSTITUTION" | "TREATY" | "STATUTE" | "REGULATION" | "CASE_LAW" | "GUIDANCE";
  jurisdiction_code: string;
  jurisdiction_name: string;
  url: string;
  publisher: string;
  licence: string;
  effective_date: string | null;
  retrieved_at: string;
};

export type SourceCitation = {
  id: string;
  kind: "document" | "legal_source";
  search_chunk: string | null;
  legal_source: LegalSourceSummary | null;
  excerpt_reference: string;
  created_at: string;
};

export type JurisdictionOption = {
  code: string;
  display_name: string;
  level: string;
  country: string | null;
};

export type AIOutput = {
  id: string;
  matter: string;
  query: string;
  content: string;
  status: AIOutputStatus;
  citations: SourceCitation[];
  jurisdiction_code: string | null;
  jurisdiction_name: string | null;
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
  organization_name: string;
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
  organization_is_firm?: boolean;
  country: string | null;
  spoken_languages: string[];
  professional_type_name: string;
  professional_type_code: string;
  jurisdiction_name: string | null;
  jurisdiction_code: string | null;
  display_title: string;
  bio: string;
  years_of_experience: number | null;
  public_location: string;
  practice_areas: string[];
  professional_name: string;
  city: CityRef | null;
  offices: Office[];
  service_areas: ServiceArea[];
  is_local: boolean;
  offers_virtual: boolean;
  is_verified: boolean;
  verified_credentials: {
    credential_type: CredentialType;
    credential_type_label: string;
    jurisdiction_label: string;
  }[];
  accepts_online_booking: boolean;
};

export type ServiceGuide = {
  id: string;
  code: string;
  display_name: string;
  summary: string;
  typical_matters: string[];
  preparation_checklist: string[];
  listed_professionals: number;
};

export type ConflictHit = {
  searched_name: string;
  searched_as: "prospect" | "other_party";
  matched_name: string;
  source: "client" | "inquiry_other_party" | "inquiry_prospect";
  severity: "conflict" | "info";
  explanation: string;
  matter_roles: { matter_title: string; role: string; matter_status: string }[];
};

export type ConflictScreen = {
  searched: string[];
  conflicts: ConflictHit[];
  info: ConflictHit[];
  notice: string;
};

export type InquiryUrgency = "" | "ROUTINE" | "SOON" | "URGENT";

export type InquiryTriage = {
  summary: string;
  practice_area: string;
  confidence: "low" | "medium" | "high";
  urgency: "ROUTINE" | "SOON" | "URGENT";
  urgency_signals: string[];
  missing_information: string[];
  suggested_questions: string[];
  provider: string;
  model: string;
  generated_at: string;
  output_id: string;
};

export type InvoiceStatus = "DRAFT" | "ISSUED" | "PARTIALLY_PAID" | "PAID" | "VOID";
export type PaymentMethod = "CARD" | "BANK_TRANSFER" | "MOBILE_MONEY" | "CASH" | "CHECK" | "OTHER";

export type InvoiceLine = {
  id: string;
  position: number;
  kind: "FEE" | "TIME" | "EXPENSE";
  description: string;
  quantity: string;
  unit_price_minor: number;
  tax_rate_bps: number;
  amount_minor: number;
  tax_minor: number;
};

export type InvoicePayment = {
  id: string;
  amount_minor: number;
  currency_code: string;
  method: PaymentMethod;
  status: "PENDING" | "SUCCEEDED" | "FAILED";
  reference: string;
  received_at: string | null;
  created_at: string;
};

export type Invoice = {
  id: string;
  number: string | null;
  status: InvoiceStatus;
  client: string;
  client_name: string;
  matter: string | null;
  matter_title: string | null;
  organization_name: string;
  currency_code: string;
  currency_exponent: number;
  issue_date: string | null;
  due_date: string | null;
  is_overdue: boolean;
  notes: string;
  subtotal_minor: number;
  tax_minor: number;
  total_minor: number;
  amount_paid_minor: number;
  balance_minor: number;
  lines: InvoiceLine[];
  payments: InvoicePayment[];
  created_at: string;
};

export type AppNotification = {
  id: string;
  kind: string;
  params: Record<string, string | number | boolean>;
  title: string;
  body: string;
  link: string;
  is_read: boolean;
  created_at: string;
};

export type Paginated<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

export type CredentialType =
  | "BAR_ADMISSION"
  | "PRACTICE_LICENSE"
  | "NOTARY_COMMISSION"
  | "CERTIFICATION"
  | "OTHER";

export type ProfessionalCredential = {
  id: string;
  credential_type: CredentialType;
  jurisdiction_code: string | null;
  jurisdiction_label: string;
  issuing_authority: string;
  identifier: string;
  issued_at: string | null;
  expires_at: string | null;
  status: "PENDING" | "VERIFIED" | "REJECTED";
  is_verified: boolean;
  verified_at: string | null;
  review_note: string;
  created_at: string;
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
  practice_area_name: string | null;
  urgency: InquiryUrgency;
  known_deadline: string | null;
  other_parties: string[];
  notice_acknowledged_at: string | null;
  matter_jurisdiction_name: string | null;
  intake_answers: { id: string; label: string; value: string | number | boolean }[];
  ai_triage: InquiryTriage | Record<string, never>;
  status: "NEW" | "ACCEPTED" | "DECLINED";
  decided_at: string | null;
  created_at: string;
  is_accepted: boolean;
  can_accept: boolean;
  can_decline: boolean;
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

// --- Scheduling, tasks & consultation booking

export type LocationType = "TEAMS" | "ZOOM" | "GOOGLE_MEET" | "PHONE" | "IN_PERSON" | "OTHER";
export type TaskPriority = "LOW" | "MEDIUM" | "HIGH" | "URGENT";
export type TaskStatus = "TODO" | "IN_PROGRESS" | "WAITING" | "DONE" | "CANCELLED";

export type Task = {
  id: string;
  title: string;
  description: string;
  priority: TaskPriority;
  status: TaskStatus;
  source: "MANUAL" | "BOOKING" | "DEADLINE";
  due_at: string | null;
  estimated_minutes: number;
  assignee: string;
  assignee_name: string;
  matter: string | null;
  matter_title: string | null;
  client: string | null;
  client_name: string | null;
  booking: string | null;
  scheduled_start: string | null;
  scheduled_end: string | null;
  completed_at: string | null;
  created_at: string;
};

export type CalendarItemKind =
  | "CONSULTATION"
  | "MEETING"
  | "COURT"
  | "TASK_BLOCK"
  | "PERSONAL"
  | "OTHER"
  | "DEADLINE";

export type CalendarItem = {
  type: "event" | "court" | "deadline";
  id: string;
  title: string;
  kind: CalendarItemKind;
  status: string;
  start_at: string;
  end_at: string;
  location_type?: LocationType | "";
  location_detail?: string;
  matter?: string | null;
  matter_title?: string | null;
  client_name?: string | null;
  source?: string;
  task_id?: string | null;
  booking_id?: string | null;
};

export type AvailabilityWindow = {
  weekday: number;
  start_time: string;
  end_time: string;
  allow_bookings: boolean;
};

export type SchedulingProfile = {
  timezone: string;
  accepts_online_booking: boolean;
  consultation_minutes: number;
  buffer_minutes: number;
  minimum_notice_hours: number;
  booking_window_days: number;
  daily_booking_limit: number;
  slot_step_minutes: number;
  offered_locations: LocationType[];
  teams_link: string;
  zoom_link: string;
  google_meet_link: string;
  office_address: string;
  windows: AvailabilityWindow[];
};

export type PublicAvailability = {
  accepts_online_booking: boolean;
  timezone?: string;
  duration_minutes?: number;
  locations?: LocationType[];
  booking_window_ends?: string;
  slots: string[];
};

export type ConsultationBooking = {
  id: string;
  professional: string;
  professional_name: string;
  organization_name: string;
  name: string;
  email: string;
  phone: string;
  message: string;
  start_at: string;
  end_at: string;
  client_timezone: string;
  location_type: LocationType;
  location_detail: string;
  meeting_url: string;
  status: "CONFIRMED" | "CANCELLED" | "COMPLETED" | "NO_SHOW";
  cancelled_at: string | null;
  created_at: string;
};
