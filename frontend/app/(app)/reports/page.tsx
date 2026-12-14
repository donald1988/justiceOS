"use client";

import Link from "next/link";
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
import { apiRequest } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { dateTime, money, query, type MyReport, type Period } from "@/lib/insights";

const BASE = "/api/v1/insights/me";

const SPECS: KpiSpec[] = [
  { key: "matters_open" },
  { key: "matters_new" },
  { key: "tasks_open" },
  { key: "tasks_overdue", lowerIsBetter: true },
  { key: "tasks_done" },
  { key: "on_time_rate", format: "percent" },
  { key: "bookings" },
  { key: "bookings_upcoming" },
  { key: "no_show_rate", format: "percent", lowerIsBetter: true },
  { key: "deadlines_soon" },
  { key: "documents_new" },
  { key: "contracts_sent" },
  { key: "contracts_signed" },
  { key: "ai_runs" },
  { key: "activity" },
];

/** A lawyer's own report: caseload, work done, billing on their matters and their full activity
 * log, ready to export for a self-audit, a time review or an inventory of open files. */
export default function MyReportPage() {
  const { t, tEnum, language } = useI18n();
  const [days, setDays] = useState<Period>(30);
  const report = useQuery({
    queryKey: ["insights-me", days],
    queryFn: () => apiRequest<MyReport>(`${BASE}/${query({ days })}`),
    placeholderData: keepPreviousData,
  });

  if (report.isError) return <p className="empty-state">{t("in.failed")}</p>;
  const data = report.data;
  if (!data) return <p className="empty-state">{t("in.loading")}</p>;
  const primary = data.money[0];
  const monthly = days > 90;

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("in.me.eyebrow")}</p>
          <h1>{t("in.me.title")}</h1>
          <p className="subtle">
            {t("in.me.lead", { name: data.person.name, firm: data.person.organization })}
          </p>
        </div>
      </section>

      <div className={`in-report${report.isFetching ? " in-refreshing" : ""}`}>
        <div className="in-toolbar">
          <PeriodPicker onChange={setDays} value={days} />
          <div className="in-exports">
            <ExportLink href={`${BASE}/export/matters/${query({ days })}`} label={t("in.export.myMatters")} />
          </div>
        </div>

        <KpiGrid kpis={data.kpis} specs={SPECS} />

        <div className="in-charts">
          <ChartCard title={t("in.chart.myActivity")} wide>
            <TrendChart data={data.charts.activity} keys={["actions", "tasks_done", "documents"]} monthly={monthly} />
          </ChartCard>
          {primary && (
            <ChartCard title={t("in.chart.myRevenue", { currency: primary.currency })} wide>
              <TrendChart
                data={data.charts.revenue}
                format={(value) => money(value, primary.currency, language)}
                keys={["invoiced", "collected"]}
                monthly={monthly}
              />
            </ChartCard>
          )}
          <ChartCard title={t("in.chart.mattersByStatus")}>
            <DonutChart data={data.charts.matters_by_status} label={(key) => tEnum("matterStatus", key)} />
          </ChartCard>
          <ChartCard title={t("in.chart.activityByArea")}>
            <HorizontalBars
              data={data.charts.activity_by_area.map((row) => ({ key: row.area, count: row.count }))}
              label={(key) => tEnum("auditArea", key)}
            />
          </ChartCard>
        </div>

        {data.money.length > 0 && (
          <section className="panel in-section">
            <h3>{t("in.money.myTitle")}</h3>
            <MoneyPanel rows={data.money} />
          </section>
        )}

        <section className="panel in-section">
          <h3>{t("in.me.matters", { n: data.matters.length })}</h3>
          <p className="subtle">{t("in.me.mattersLead")}</p>
          {data.matters.length === 0 ? (
            <p className="subtle in-empty">{t("in.me.noMatters")}</p>
          ) : (
            <div className="in-table-wrap">
              <table className="in-table">
                <thead>
                  <tr>
                    <th>{t("in.me.matter")}</th>
                    <th>{t("in.me.client")}</th>
                    <th>{t("in.me.status")}</th>
                    <th>{t("in.me.priority")}</th>
                    <th>{t("in.me.myRole")}</th>
                    <th>{t("in.me.updated")}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.matters.map((matter) => (
                    <tr key={matter.id}>
                      <td>
                        <Link className="vf-link" href={`/matters/${matter.id}`}>
                          {matter.title}
                        </Link>
                        <small>{matter.number}</small>
                      </td>
                      <td>{matter.client}</td>
                      <td>{tEnum("matterStatus", matter.status)}</td>
                      <td>{tEnum("priority", matter.priority)}</td>
                      <td>{matter.is_lead ? t("in.me.lead_") : t("in.me.team")}</td>
                      <td className="in-nowrap">{dateTime(matter.updated_at, language)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <div className="in-two">
          <section className="panel in-section">
            <h3>{t("in.me.tasks")}</h3>
            {data.tasks.length === 0 ? (
              <p className="subtle in-empty">{t("in.me.noTasks")}</p>
            ) : (
              <ul className="in-list">
                {data.tasks.map((task) => (
                  <li key={task.id}>
                    <span>
                      {task.title}
                      {task.matter && <small>{task.matter}</small>}
                    </span>
                    <span className={task.overdue ? "in-bad" : "subtle"}>
                      {task.due_at ? dateTime(task.due_at, language) : t(`status.${task.status}` as MessageKey)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="panel in-section">
            <h3>{t("in.me.deadlines")}</h3>
            {data.deadlines.length === 0 ? (
              <p className="subtle in-empty">{t("in.me.noDeadlines")}</p>
            ) : (
              <ul className="in-list">
                {data.deadlines.map((deadline) => (
                  <li key={deadline.id}>
                    <span>
                      {deadline.title}
                      <small>{deadline.matter}</small>
                    </span>
                    <span className="subtle">{dateTime(deadline.due_at, language)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <ActivityFeed
          areas={data.charts.activity_by_area.map((row) => row.area)}
          base={BASE}
          days={days}
          key={days}
        />
      </div>
    </>
  );
}
