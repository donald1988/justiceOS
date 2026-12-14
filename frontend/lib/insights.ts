/** Reports and audit insights (/api/v1/insights/...): firm workspace, my report, platform. */

import { currencyExponent, formatMoney } from "./money";

export const PERIODS = [7, 30, 90, 365] as const;
export type Period = (typeof PERIODS)[number];

/** A count for the period, and for the period of the same length just before it. */
export type Kpi = { value: number | null; previous?: number; verified?: number };

export type MoneyRow = {
  currency: string;
  invoiced: { value: number; previous: number };
  collected: { value: number; previous: number };
  outstanding: number;
  overdue: number;
  overdue_invoices: number;
  collection_rate: number | null;
};

export type SeriesPoint = { date: string } & Record<string, number | string>;
export type Breakdown = { key: string; count: number }[];
export type AreaBreakdown = { area: string; count: number }[];

export type PersonRow = {
  membership_id: string;
  user_id: string;
  name: string;
  email: string;
  role: string;
  is_lawyer: boolean;
  verification_status: string | null;
  has_mfa: boolean;
  joined_at: string;
  last_login: string | null;
  last_activity: string | null;
  open_matters: number;
  new_matters: number;
  open_tasks: number;
  overdue_tasks: number;
  tasks_done: number;
  bookings: number;
  documents: number;
  invoiced: number;
  actions: number;
};

export type Finding = { key: string; severity: "high" | "medium" | "info"; count: number };
export type InventoryItem = { key: string; total: number; active: number };
export type ReportPeriod = { days: number; start: string; end: string };

export type FirmReport = {
  period: ReportPeriod;
  organization: { id: string; name: string };
  currency: string | null;
  kpis: Record<string, Kpi>;
  money: MoneyRow[];
  charts: {
    activity: SeriesPoint[];
    revenue: SeriesPoint[];
    matters_by_status: Breakdown;
    matters_by_area: Breakdown;
    activity_by_area: AreaBreakdown;
    tasks_by_status: Breakdown;
  };
  people: PersonRow[];
  attention: Finding[];
  inventory: InventoryItem[];
};

export type MyReport = {
  period: ReportPeriod;
  person: { name: string; email: string; role: string; organization: string; verification_status: string | null };
  currency: string | null;
  kpis: Record<string, Kpi>;
  money: MoneyRow[];
  charts: {
    activity: SeriesPoint[];
    revenue: SeriesPoint[];
    activity_by_area: AreaBreakdown;
    matters_by_status: Breakdown;
  };
  matters: {
    id: string;
    number: string;
    title: string;
    client: string;
    status: string;
    priority: string;
    is_lead: boolean;
    updated_at: string;
  }[];
  tasks: { id: string; title: string; priority: string; status: string; due_at: string | null; overdue: boolean; matter: string }[];
  deadlines: { id: string; title: string; due_at: string; matter: string }[];
};

export type PlatformReport = {
  period: ReportPeriod;
  kpis: Record<string, Kpi>;
  money: MoneyRow[];
  charts: {
    growth: SeriesPoint[];
    activity: SeriesPoint[];
    activity_by_area: AreaBreakdown;
    verification: Breakdown;
    user_kinds: Breakdown;
  };
  top_organizations: {
    id: string;
    name: string;
    country: string | null;
    members: number;
    open_matters: number;
    actions: number;
    failed: number;
    created_at: string;
  }[];
  organizations: { id: string; name: string }[];
};

export type ActivityRow = {
  id: string;
  timestamp: string;
  actor_id: string | null;
  actor_name: string;
  actor_email: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  matter_id: string | null;
  success: boolean;
  failure_reason: string;
  sensitivity: string;
  ip_address: string | null;
  organization?: string;
  organization_id?: string | null;
};

export type ActivityPage = { count: number; page: number; page_size: number; results: ActivityRow[] };

export function money(minor: number, currency: string, locale: string) {
  return formatMoney(minor, currency, currencyExponent(currency), locale);
}

export function percent(value: number | null | undefined, locale: string) {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 0 }).format(value);
}

export function number(value: number | null | undefined, locale: string) {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat(locale).format(value);
}

/** Change against the previous period, as a whole percentage; null when there is nothing to compare. */
export function change(kpi: Pick<Kpi, "value" | "previous">): number | null {
  if (kpi.previous === undefined || kpi.value === null) return null;
  if (kpi.previous === 0) return kpi.value === 0 ? 0 : null;
  return Math.round(((kpi.value - kpi.previous) / kpi.previous) * 100);
}

export function shortDate(iso: string, locale: string, monthly: boolean) {
  const date = new Date(`${iso}T12:00:00Z`);
  return date.toLocaleDateString(locale, monthly ? { month: "short", year: "2-digit" } : { day: "numeric", month: "short" });
}

export function dateTime(iso: string | null | undefined, locale: string) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" });
}

/** Query string for a report or feed request; empty values are left out. */
export function query(params: Record<string, string | number | undefined | null>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

/** Chart colours: the app's green, gold and navy first, then muted companions. */
export const CHART_COLORS = ["#1a9b5c", "#b98435", "#11362a", "#5b8db8", "#bf5a4b", "#8a6fb3", "#67737d", "#c9a227"];
