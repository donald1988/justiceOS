"use client";

import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ShieldCheck, ShieldOff } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { dateTime, money, number, query, type FirmReport, type Period } from "@/lib/insights";

import ActivityFeed from "./activity-feed";
import {
  ChartCard,
  DonutChart,
  ExportLink,
  Findings,
  HorizontalBars,
  Inventory,
  KpiGrid,
  MoneyPanel,
  PeriodPicker,
  TrendChart,
  type KpiSpec,
} from "./report-ui";

const BASE = "/api/v1/insights/firm";

/** The firm administrator's overview: health of the workspace, each lawyer's workload and
 * results, what an auditor would flag, the full inventory and the searchable audit trail. */
export default function FirmInsights() {
  const { t, tEnum, language } = useI18n();
  const [days, setDays] = useState<Period>(30);
  const report = useQuery({
    queryKey: ["insights-firm", days],
    queryFn: () => apiRequest<FirmReport>(`${BASE}/${query({ days })}`),
    placeholderData: keepPreviousData,
  });

  if (report.isError) {
    const denied = report.error instanceof ApiError && report.error.status === 403;
    return <p className="empty-state">{denied ? t("in.firm.denied") : t("in.failed")}</p>;
  }
  const data = report.data;
  if (!data) return <p className="empty-state">{t("in.loading")}</p>;

  const k = data.kpis;
  const primary = data.money[0];
  const monthly = days > 90;
  const specs: KpiSpec[] = [
    { key: "members" },
    {
      key: "lawyers",
      note: t("in.note.verified", { n: number(k.lawyers?.verified ?? 0, language) }),
    },
    { key: "matters_open" },
    { key: "matters_new" },
    { key: "clients_active" },
    { key: "clients_new" },
    { key: "bookings" },
    { key: "no_show_rate", format: "percent", lowerIsBetter: true },
    { key: "tasks_open" },
    { key: "tasks_overdue", lowerIsBetter: true },
    { key: "tasks_done" },
    { key: "on_time_rate", format: "percent" },
    { key: "deadlines_soon" },
    { key: "documents_new" },
    { key: "contracts_sent" },
    { key: "contracts_signed" },
    { key: "contracts_waiting" },
    { key: "activity" },
    { key: "failed_actions", lowerIsBetter: true },
    { key: "failed_logins", lowerIsBetter: true },
  ];

  return (
    <div className={`in-report${report.isFetching ? " in-refreshing" : ""}`}>
      <div className="in-toolbar">
        <PeriodPicker onChange={setDays} value={days} />
        <div className="in-exports">
          <ExportLink href={`${BASE}/export/people/${query({ days })}`} label={t("in.export.people")} />
          <ExportLink href={`${BASE}/export/matters/${query({ days })}`} label={t("in.export.matters")} />
          <ExportLink href={`${BASE}/export/inventory/${query({ days })}`} label={t("in.export.inventory")} />
        </div>
      </div>

      <section className="panel in-section">
        <h3>{t("in.findings.title")}</h3>
        <p className="subtle">{t("in.findings.lead")}</p>
        <Findings items={data.attention} />
      </section>

      <KpiGrid kpis={k} specs={specs} />

      <div className="in-charts">
        <ChartCard title={t("in.chart.activity")} wide>
          <TrendChart data={data.charts.activity} keys={["actions", "matters", "documents"]} monthly={monthly} />
        </ChartCard>
        <ChartCard title={primary ? t("in.chart.revenue", { currency: primary.currency }) : t("in.chart.revenueNone")} wide>
          <TrendChart
            data={data.charts.revenue}
            format={primary ? (value) => money(value, primary.currency, language) : undefined}
            keys={["invoiced", "collected"]}
            monthly={monthly}
          />
        </ChartCard>
        <ChartCard title={t("in.chart.mattersByStatus")}>
          <DonutChart data={data.charts.matters_by_status} label={(key) => tEnum("matterStatus", key)} />
        </ChartCard>
        <ChartCard title={t("in.chart.mattersByArea")}>
          <HorizontalBars data={data.charts.matters_by_area} label={(key) => key || t("in.chart.noArea")} />
        </ChartCard>
        <ChartCard title={t("in.chart.activityByArea")}>
          <HorizontalBars
            data={data.charts.activity_by_area.map((row) => ({ key: row.area, count: row.count }))}
            label={(key) => tEnum("auditArea", key)}
          />
        </ChartCard>
        <ChartCard title={t("in.chart.tasksByStatus")}>
          <DonutChart data={data.charts.tasks_by_status} label={(key) => t(`status.${key}` as MessageKey)} />
        </ChartCard>
      </div>

      <section className="panel in-section">
        <h3>{t("in.money.title")}</h3>
        <MoneyPanel rows={data.money} />
      </section>

      <section className="panel in-section">
        <h3>{t("in.people.title")}</h3>
        <p className="subtle">{t("in.people.lead")}</p>
        <div className="in-table-wrap">
          <table className="in-table">
            <thead>
              <tr>
                <th>{t("in.people.person")}</th>
                <th>{t("in.people.verification")}</th>
                <th>{t("in.people.mfa")}</th>
                <th>{t("in.people.openMatters")}</th>
                <th>{t("in.people.tasks")}</th>
                <th>{t("in.people.done")}</th>
                <th>{t("in.people.bookings")}</th>
                <th>{t("in.people.documents")}</th>
                {primary && <th>{t("in.people.invoiced", { currency: primary.currency })}</th>}
                <th>{t("in.people.actions")}</th>
                <th>{t("in.people.lastActive")}</th>
              </tr>
            </thead>
            <tbody>
              {data.people.map((person) => (
                <tr key={person.membership_id}>
                  <td>
                    <strong>{person.name}</strong>
                    <small>
                      {person.role} · {person.email}
                    </small>
                  </td>
                  <td>
                    {person.is_lawyer ? (
                      <span className={`badge ${person.verification_status === "VERIFIED" ? "ok" : "warn"}`}>
                        {t(`vf.status.${person.verification_status}` as MessageKey)}
                      </span>
                    ) : (
                      <span className="subtle">{t("in.people.notLawyer")}</span>
                    )}
                  </td>
                  <td>
                    {person.has_mfa ? (
                      <ShieldCheck aria-label={t("in.people.mfaOn")} className="in-ok" size={16} />
                    ) : (
                      <ShieldOff aria-label={t("in.people.mfaOff")} className="in-bad" size={16} />
                    )}
                  </td>
                  <td>{number(person.open_matters, language)}</td>
                  <td>
                    {number(person.open_tasks, language)}
                    {person.overdue_tasks > 0 && (
                      <small className="in-bad">{t("in.people.overdue", { n: person.overdue_tasks })}</small>
                    )}
                  </td>
                  <td>{number(person.tasks_done, language)}</td>
                  <td>{number(person.bookings, language)}</td>
                  <td>{number(person.documents, language)}</td>
                  {primary && <td>{money(person.invoiced, primary.currency, language)}</td>}
                  <td>{number(person.actions, language)}</td>
                  <td className="in-nowrap">{dateTime(person.last_activity, language)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel in-section">
        <h3>{t("in.inventory.title")}</h3>
        <p className="subtle">{t("in.inventory.lead")}</p>
        <Inventory items={data.inventory} />
      </section>

      <ActivityFeed
        areas={data.charts.activity_by_area.map((row) => row.area)}
        base={BASE}
        days={days}
        key={days}
        people={data.people.map((person) => ({ id: person.user_id, name: person.name }))}
      />
    </div>
  );
}
