"use client";

import { useMemo, useState } from "react";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  ChartCard,
  DonutChart,
  ExportLink,
  KpiGrid,
  PeriodPicker,
  TrendChart,
  type KpiSpec,
} from "@/components/insights/report-ui";
import StaffShell from "@/components/staff-shell";
import { apiRequest, ApiError, ensureCsrfCookie, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { dateTime, money, number, query, type Kpi, type Period } from "@/lib/insights";
import { useSession } from "@/lib/session";

const BASE = "/api/v1/insights/platform";
const METHODS = ["BANK_TRANSFER", "MOBILE_MONEY", "CARD", "CASH", "CHECK", "OTHER"] as const;
const FILTERS = ["all", "past_due", "owing", "paying", "free", "canceled", "over_seats"] as const;
type Filter = (typeof FILTERS)[number];
const PAGE = 50;

type Firm = {
  organization_id: string;
  name: string;
  country: string | null;
  plan_code: string;
  plan_name: string;
  price_cents: number;
  interval: "MONTH" | "YEAR";
  status: "TRIALING" | "ACTIVE" | "PAST_DUE" | "CANCELED";
  seats_used: number;
  seat_limit: number | null;
  over_seat_limit: boolean;
  current_period_end: string | null;
  owed_cents: number;
  overdue_cents: number;
  oldest_due: string | null;
  days_overdue: number;
  last_paid_at: string | null;
  paid_total_cents: number;
  owners: string[];
  since: string;
};

type Charge = {
  id: string;
  organization_id: string;
  organization: string;
  plan: string;
  amount_cents: number;
  period_start: string;
  period_end: string;
  due_date: string;
  overdue: boolean;
};

type Report = {
  currency: string;
  kpis: Record<string, Kpi>;
  charts: {
    collected: { date: string; collected: number }[];
    plans: { key: string; count: number }[];
    statuses: { key: string; count: number }[];
  };
  plans: { code: string; name: string; price_cents: number; interval: string }[];
  firms: Firm[];
  due_charges: Charge[];
};

const STATUS_TONE: Record<Firm["status"], string> = {
  ACTIVE: "ok",
  TRIALING: "ok",
  PAST_DUE: "danger",
  CANCELED: "warn",
};

function matches(firm: Firm, filter: Filter) {
  switch (filter) {
    case "past_due":
      return firm.status === "PAST_DUE";
    case "owing":
      return firm.owed_cents > 0;
    case "paying":
      return firm.price_cents > 0 && firm.status !== "CANCELED";
    case "free":
      return firm.price_cents === 0 && firm.status !== "CANCELED";
    case "canceled":
      return firm.status === "CANCELED";
    case "over_seats":
      return firm.over_seat_limit;
    default:
      return true;
  }
}

/** Platform auditors see who pays and who owes; administrators also record payments, waive
 * charges and move firms between plans. Every one of those actions is audited. */
export default function SubscriptionsPage() {
  return (
    <StaffShell role="platform_auditor">
      <Subscriptions />
    </StaffShell>
  );
}

function Subscriptions() {
  const { t, language } = useI18n();
  const queryClient = useQueryClient();
  const isAdmin = useSession().data?.user.platform_roles?.includes("superuser") ?? false;
  const [days, setDays] = useState<Period>(30);
  const [filter, setFilter] = useState<Filter>("past_due");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [paying, setPaying] = useState<Charge | null>(null);
  const [payment, setPayment] = useState({ method: "BANK_TRANSFER", reference: "", note: "" });

  const report = useQuery({
    queryKey: ["staff-subscriptions", days],
    queryFn: () => apiRequest<Report>(`${BASE}/subscriptions/${query({ days })}`),
    placeholderData: keepPreviousData,
  });

  const firms = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return (report.data?.firms ?? []).filter(
      (firm) =>
        matches(firm, filter) &&
        (!needle || firm.name.toLowerCase().includes(needle) || firm.owners.some((o) => o.toLowerCase().includes(needle)))
    );
  }, [report.data, filter, search]);

  if (report.isError) return <p className="empty-state">{t("in.failed")}</p>;
  const data = report.data;
  if (!data) return <p className="empty-state">{t("in.loading")}</p>;
  const usd = (cents: number) => money(cents, data.currency, language);
  const pages = Math.max(1, Math.ceil(firms.length / PAGE));
  const shown = firms.slice((page - 1) * PAGE, page * PAGE);

  async function act(path: string, body: unknown) {
    setError(null);
    setBusy(true);
    try {
      await ensureCsrfCookie();
      await apiRequest(path, { method: "POST", body });
      await queryClient.invalidateQueries({ queryKey: ["staff-subscriptions"] });
      return true;
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("in.failed"));
      return false;
    } finally {
      setBusy(false);
    }
  }

  const specs: KpiSpec[] = [
    { key: "mrr", format: "money", currency: data.currency },
    { key: "paying_firms" },
    { key: "free_firms" },
    { key: "past_due_firms", lowerIsBetter: true },
    { key: "owed", format: "money", currency: data.currency, lowerIsBetter: true },
    { key: "overdue", format: "money", currency: data.currency, lowerIsBetter: true },
    { key: "collected", format: "money", currency: data.currency },
    { key: "canceled", lowerIsBetter: true },
    { key: "over_seat_limit", lowerIsBetter: true },
  ];

  return (
    <div className={`in-report${report.isFetching ? " in-refreshing" : ""}`}>
      <div className="welcome-row">
        <div>
          <p className="eyebrow">{t("in.platform.eyebrow")}</p>
          <h1>{t("sub.title")}</h1>
          <p className="subtle">{t("sub.lead")}</p>
        </div>
      </div>
      <div className="in-toolbar">
        <PeriodPicker onChange={setDays} value={days} />
        <div className="in-exports">
          <ExportLink href={`${BASE}/export/subscriptions/`} label={t("sub.export")} />
        </div>
      </div>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}

      <KpiGrid kpis={data.kpis} specs={specs} />

      <section className="panel in-section">
        <h3>{t("sub.due.title", { n: data.due_charges.length })}</h3>
        <p className="subtle">{isAdmin ? t("sub.due.leadAdmin") : t("sub.due.lead")}</p>
        {data.due_charges.length === 0 ? (
          <p className="in-allclear">{t("sub.due.none")}</p>
        ) : (
          <div className="in-table-wrap">
            <table className="in-table">
              <thead>
                <tr>
                  <th>{t("sub.firm")}</th>
                  <th>{t("sub.period")}</th>
                  <th>{t("sub.amount")}</th>
                  <th>{t("sub.dueDate")}</th>
                  {isAdmin && <th />}
                </tr>
              </thead>
              <tbody>
                {data.due_charges.map((charge) => (
                  <tr key={charge.id}>
                    <td>
                      <strong>{charge.organization}</strong>
                      <small>{charge.plan}</small>
                    </td>
                    <td className="in-nowrap">
                      {new Date(charge.period_start).toLocaleDateString(language)} –{" "}
                      {new Date(charge.period_end).toLocaleDateString(language)}
                    </td>
                    <td>{usd(charge.amount_cents)}</td>
                    <td className={charge.overdue ? "in-bad in-nowrap" : "in-nowrap"}>
                      {new Date(`${charge.due_date}T12:00:00`).toLocaleDateString(language)}
                      {charge.overdue && <small>{t("sub.overdue")}</small>}
                    </td>
                    {isAdmin && (
                      <td className="in-nowrap">
                        <div className="team-actions">
                          <button className="vf-primary" disabled={busy} onClick={() => setPaying(charge)} type="button">
                            {t("sub.recordPayment")}
                          </button>
                          <button
                            className="vf-secondary"
                            disabled={busy}
                            onClick={() => {
                              const note = window.prompt(t("sub.waivePrompt", { firm: charge.organization }));
                              if (note?.trim()) void act(`/api/v1/staff/subscriptions/charges/${charge.id}/waive/`, { note });
                            }}
                            type="button"
                          >
                            {t("sub.waive")}
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {paying && (
          <form
            className="team-form sub-pay"
            onSubmit={async (event) => {
              event.preventDefault();
              if (await act(`/api/v1/staff/subscriptions/charges/${paying.id}/paid/`, payment)) {
                setPaying(null);
                setPayment({ method: "BANK_TRANSFER", reference: "", note: "" });
              }
            }}
          >
            <p>
              <strong>{t("sub.payFor", { firm: paying.organization, amount: usd(paying.amount_cents) })}</strong>
            </p>
            <label>
              {t("sub.method")}
              <select onChange={(event) => setPayment({ ...payment, method: event.target.value })} value={payment.method}>
                {METHODS.map((method) => (
                  <option key={method} value={method}>
                    {t(`sub.method.${method}` as MessageKey)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t("sub.reference")}
              <input onChange={(event) => setPayment({ ...payment, reference: event.target.value })} value={payment.reference} />
            </label>
            <label>
              {t("sub.note")}
              <input onChange={(event) => setPayment({ ...payment, note: event.target.value })} value={payment.note} />
            </label>
            <div className="team-actions">
              <button className="vf-primary" disabled={busy} type="submit">
                {t("sub.confirmPayment")}
              </button>
              <button className="vf-secondary" onClick={() => setPaying(null)} type="button">
                {t("staff.team.cancel")}
              </button>
            </div>
          </form>
        )}
      </section>

      <div className="in-charts">
        <ChartCard title={t("sub.chart.collected", { currency: data.currency })} wide>
          <TrendChart data={data.charts.collected} format={usd} keys={["collected"]} monthly={days > 90} />
        </ChartCard>
        <ChartCard title={t("sub.chart.plans")}>
          <DonutChart data={data.charts.plans} label={(key) => key} />
        </ChartCard>
        <ChartCard title={t("sub.chart.statuses")}>
          <DonutChart data={data.charts.statuses} label={(key) => t(`sub.status.${key}` as MessageKey)} />
        </ChartCard>
      </div>

      <section className="panel in-section">
        <h3>{t("sub.firms.title")}</h3>
        <div className="in-filters">
          <input
            aria-label={t("sub.search")}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            placeholder={t("sub.search")}
            type="search"
            value={search}
          />
          <div className="in-period" role="group">
            {FILTERS.map((key) => (
              <button
                aria-pressed={filter === key}
                className={filter === key ? "active" : ""}
                key={key}
                onClick={() => {
                  setFilter(key);
                  setPage(1);
                }}
                type="button"
              >
                {t(`sub.filter.${key}` as MessageKey)}
              </button>
            ))}
          </div>
        </div>
        {shown.length === 0 ? (
          <p className="subtle in-empty">{t("sub.firms.none")}</p>
        ) : (
          <div className="in-table-wrap">
            <table className="in-table">
              <thead>
                <tr>
                  <th>{t("sub.firm")}</th>
                  <th>{t("sub.plan")}</th>
                  <th>{t("sub.status")}</th>
                  <th>{t("sub.seats")}</th>
                  <th>{t("sub.renews")}</th>
                  <th>{t("sub.owed")}</th>
                  <th>{t("sub.lastPaid")}</th>
                  {isAdmin && <th>{t("sub.changePlan")}</th>}
                </tr>
              </thead>
              <tbody>
                {shown.map((firm) => (
                  <tr key={firm.organization_id}>
                    <td>
                      <strong>{firm.name}</strong>
                      <small>{firm.owners.join(", ") || t("sub.noOwner")}</small>
                    </td>
                    <td>
                      {firm.plan_name}
                      <small>
                        {firm.price_cents > 0
                          ? t(firm.interval === "YEAR" ? "sub.perYear" : "sub.perMonth", { price: usd(firm.price_cents) })
                          : t("sub.free")}
                      </small>
                    </td>
                    <td>
                      <span className={`badge ${STATUS_TONE[firm.status]}`}>{t(`sub.status.${firm.status}` as MessageKey)}</span>
                    </td>
                    <td className={firm.over_seat_limit ? "in-bad" : ""}>
                      {number(firm.seats_used, language)} / {firm.seat_limit ?? "∞"}
                    </td>
                    <td className="in-nowrap">{firm.current_period_end ? dateTime(firm.current_period_end, language) : "—"}</td>
                    <td className={firm.overdue_cents ? "in-bad" : ""}>
                      {firm.owed_cents ? usd(firm.owed_cents) : "—"}
                      {firm.days_overdue > 0 && <small>{t("sub.daysLate", { n: firm.days_overdue })}</small>}
                    </td>
                    <td className="in-nowrap">{firm.last_paid_at ? dateTime(firm.last_paid_at, language) : "—"}</td>
                    {isAdmin && (
                      <td>
                        <select
                          aria-label={t("sub.changePlan")}
                          disabled={busy}
                          onChange={(event) => {
                            const plan = event.target.value;
                            if (plan !== firm.plan_code && window.confirm(t("sub.confirmPlan", { firm: firm.name, plan })))
                              void act(`/api/v1/staff/subscriptions/firms/${firm.organization_id}/plan/`, { plan_code: plan });
                          }}
                          value={firm.plan_code}
                        >
                          {data.plans.map((plan) => (
                            <option key={plan.code} value={plan.code}>
                              {plan.name}
                            </option>
                          ))}
                        </select>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {firms.length > PAGE && (
          <div className="in-pager">
            <button disabled={page <= 1} onClick={() => setPage(page - 1)} type="button">
              {t("in.feed.prev")}
            </button>
            <span>{t("sub.page", { page, pages, total: firms.length })}</span>
            <button disabled={page >= pages} onClick={() => setPage(page + 1)} type="button">
              {t("in.feed.next")}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
