// Types for contracts, templates, branding and e-signature (backend app: apps/contracts).

export type ContractStatus = "DRAFT" | "SENT" | "COMPLETED" | "DECLINED" | "VOIDED";
export type VariableType = "text" | "textarea" | "date" | "money" | "number";

export type ContractSection = { id: string; heading: string; body: string };
export type ContractVariable = {
  key: string;
  label: string;
  type: VariableType;
  required?: boolean;
  default?: string;
};

export type ContractTemplate = {
  id: string;
  name: string;
  description: string;
  language: "en" | "fr" | "es";
  sections: ContractSection[];
  variables: ContractVariable[];
  is_starter: boolean;
  updated_at: string;
};

export type Branding = {
  firm_name: string;
  accent_color: string;
  letterhead: string;
  footer: string;
  has_logo: boolean;
  updated_at: string;
};

export type ContractSigner = {
  id: string;
  role: "CLIENT" | "FIRM";
  name: string;
  status: "PENDING" | "SIGNED" | "DECLINED";
  signed_at: string | null;
  typed_name: string;
  decline_reason: string;
  is_me: boolean;
};

export type ContractEvent = { kind: string; actor_name: string; created_at: string };

export type ContractPreview = {
  title: string;
  language: string;
  sections: ContractSection[];
  missing: string[];
};

export type ContractSummary = {
  id: string;
  title: string;
  status: ContractStatus;
  client: string;
  client_name: string;
  matter: string | null;
  matter_title: string | null;
  firm_name: string;
  language: string;
  sent_at: string | null;
  completed_at: string | null;
  updated_at: string;
};

export type ContractDetail = ContractSummary & {
  sections: ContractSection[];
  variables: ContractVariable[];
  values: Record<string, string>;
  content_hash: string;
  expires_at: string | null;
  status_reason: string;
  preview: ContractPreview;
  signers: ContractSigner[];
  events: ContractEvent[];
  branding: { accent_color: string; letterhead: string; footer: string; has_logo: boolean };
  builtin_variables: { key: string; label: string }[];
};

export type PortalContract = ContractSummary & {
  content_hash: string;
  expires_at: string | null;
  preview: ContractPreview;
  signers: ContractSigner[];
  branding: ContractDetail["branding"];
  consent_text?: string;
  my_status?: ContractSigner["status"] | null;
};

export function newSectionId(): string {
  return Math.random().toString(36).slice(2, 10);
}
