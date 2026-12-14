"use client";

import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";

import ActivityFeed from "@/components/insights/activity-feed";
import {
  ChartCard,
  DonutChart,
  ExportLink,
  HorizontalBars,
  KpiGrid,
  MoneyPanel,
  PeriodPicker,
  TrendChart,
  type KpiSpec,
} from "@/components/insights/report-ui";
import StaffShell from "@/components/staff-shell";
import { apiRequest } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { dateTime, number, query, type Period, type PlatformReport } from "@/lib/insights";

const BASE = "/api/v1/insights/platform";

/** Platform auditors and administrators: growth, usage, trust and security across every firm,
 * the platform inventory and the audit trail of the whole app. */
export default function PlatformInsightsPage() {
  return (
    <StaffShell role="platform_auditor">
      <PlatformInsights />
    </StaffShell>
  );
}

function PlatformInsights() {
  const { t, tEnum, language } = useI18n();
  const [days, setDays] = useState<Period>(30);
  const report = useQuery({
    queryKey: ["insights-platform", days],
    queryFn: () => apiRequest<PlatformReport>(`${BASE}/${query({ days })}`),
    placeholderData: keepPreviousData,
  });
  if (report.isError) return <p className="empty-state">{t("in.failed")}</p>;
  const data = report.data;
  if (!data) return <p className="empty-state">{t("in.loading")}</p>;
  const k = data.kpis;
  const monthly = days > 90;

  const specs: KpiSpec[] = [
    { key: "users" },
    { key: "users_new" },
    { key: "users_active" },
    { key: "organizations" },
    { key: "organizations_new" },
    { key: "lawyers", note: t("in.note.verified", { n: number(k.lawyers?.verified ?? 0, language) }) },
    { key: "verification_queue", lowerIsBetter: true },
    { key: "blocking_flags", lowerIsBetter: true },
    { key: "matters_new" },
    { key: "bookings" },
    { key: "documents_new" },
    { key: "contracts_signed" },
    { key: "ai_runs" },
    { key: "activity" },
    { key: "failed_actions", lowerIsBetter: true },
    { key: "failed_logins", lowerIsBetter: true },
    { key: "suspicious_logins", lowerIsBetter: true },
  ];

  return (
    <div className={`in-report${report.isFetching ? " in-refreshing" : ""}`}>
      <div className="welcome-row">
        <div>
          <p className="eyebrow">{t("in.platform.eyebrow")}</p>
          <h1>{t("in.platform.title")}</h1>
          <p className="subtle">{t("in.platform.lead")}</p>
        </div>
      </div>
      <div className="in-toolbar">
        <PeriodPicker onChange={setDays} value={days} />
        <div className="in-exports">
          <ExportLink href={`${BASE}/export/organizations/`} label={t("in.export.organizations")} />
          <ExportLink href={`${BASE}/export/users/`} label={t("in.export.users")} />
        </div>
      </div>

      <KpiGrid kpis={k} specs={specs} />
      {k.ai_cost && (
        <p className="subtle in-footnote">
          {t("in.platform.aiCost", {
            cost: new Intl.NumberFormat(language, { style: "currency", currency: "USD" }).format(k.ai_cost.value ?? 0),
          })}
        </p>
      )}

      <div className="in-charts">
        <ChartCard title={t("in.chart.growth")} wide>
          <TrendChart data={data.charts.growth} keys={["users", "organizations", "lawyers"]} monthly={monthly} />
        </ChartCard>
        <ChartCard title={t("in.chart.platformActivity")} wide>
          <TrendChart data={data.charts.activity} keys={["actions", "logins", "failed_logins"]} monthly={monthly} />
        </ChartCard>
        <ChartCard title={t("in.chart.verification")}>
          <DonutChart data={data.charts.verification} label={(key) => t(`vf.status.${key}` as MessageKey)} />
        </ChartCard>
        <ChartCard title={t("in.chart.userKinds")}>
          <DonutChart data={data.charts.user_kinds} label={(key) => t(`in.userKind.${key}` as MessageKey)} />
        </ChartCard>
        <ChartCard title={t("in.chart.activityByArea")} wide>
          <HorizontalBars
            data={data.charts.activity_by_area.map((row) => ({ key: row.area, count: row.count }))}
            label={(key) => tEnum("auditArea", key)}
          />
        </ChartCard>
      </div>

      <section className="panel in-section">
        <h3>{t("in.money.platformTitle")}</h3>
        <p className="subtle">{t("in.money.platformLead")}</p>
        <MoneyPanel rows={data.money} />
      </section>

      <section className="panel in-section">
        <h3>{t("in.platform.top")}</h3>
        {data.top_organizations.length === 0 ? (
          <p className="subtle in-empty">{t("in.chart.empty")}</p>
        ) : (
          <div className="in-table-wrap">
            <table className="in-table">
              <thead>
                <tr>
                  <th>{t("in.platform.org")}</th>
                  <th>{t("in.platform.members")}</th>
                  <th>{t("in.platform.openMatters")}</th>
                  <th>{t("in.platform.actions")}</th>
                  <th>{t("in.platform.failed")}</th>
                  <th>{t("in.platform.since")}</th>
                </tr>
              </thead>
              <tbody>
                {data.top_organizations.map((org) => (
                  <tr key={org.id}>
                    <td>
                      <strong>{org.name}</strong>
                      {org.country && <small>{org.country}</small>}
                    </td>
                    <td>{number(org.members, language)}</td>
                    <td>{number(org.open_matters, language)}</td>
                    <td>{number(org.actions, language)}</td>
                    <td className={org.failed ? "in-bad" : ""}>{number(org.failed, language)}</td>
                    <td className="in-nowrap">{dateTime(org.created_at, language)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ActivityFeed
        areas={data.charts.activity_by_area.map((row) => row.area)}
        base={BASE}
        days={days}
        key={days}
        organizations={data.organizations}
      />
    </div>
  );
}
