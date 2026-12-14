"use client";

import { AlertTriangle, ArrowDownRight, ArrowUpRight, Download, Info, ShieldAlert } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useI18n, type MessageKey } from "@/lib/i18n";
import {
  CHART_COLORS,
  PERIODS,
  change,
  money,
  number,
  percent,
  shortDate,
  type Finding,
  type InventoryItem,
  type Kpi,
  type MoneyRow,
  type Period,
  type SeriesPoint,
} from "@/lib/insights";

export function PeriodPicker({ value, onChange }: { value: Period; onChange: (days: Period) => void }) {
  const { t } = useI18n();
  return (
    <div aria-label={t("in.period")} className="in-period" role="group">
      {PERIODS.map((days) => (
        <button
          aria-pressed={value === days}
          className={value === days ? "active" : ""}
          key={days}
          onClick={() => onChange(days)}
          type="button"
        >
          {t(`in.period.${days}` as MessageKey)}
        </button>
      ))}
    </div>
  );
}

export type KpiSpec = {
  key: string;
  format?: "number" | "percent" | "money";
  /** Currency for `money` KPIs (values are in minor units). */
  currency?: string;
  /** True when a rise is bad news (overdue tasks, failed sign-ins...). */
  lowerIsBetter?: boolean;
  /** Extra line under the value, already translated. */
  note?: string;
};

export function KpiGrid({ kpis, specs }: { kpis: Record<string, Kpi>; specs: KpiSpec[] }) {
  const { t, language } = useI18n();
  return (
    <div className="in-kpis">
      {specs
        .filter((spec) => kpis[spec.key])
        .map((spec) => {
          const kpi = kpis[spec.key];
          const delta = change(kpi);
          const good = delta === null || delta === 0 ? null : spec.lowerIsBetter ? delta < 0 : delta > 0;
          return (
            <div className="in-kpi" key={spec.key}>
              <span className="in-kpi-label">{t(`in.kpi.${spec.key}` as MessageKey)}</span>
              <strong>
                {spec.format === "percent"
                  ? percent(kpi.value, language)
                  : spec.format === "money" && spec.currency
                    ? money(kpi.value ?? 0, spec.currency, language)
                    : number(kpi.value, language)}
              </strong>
              {spec.note && <span className="in-kpi-note">{spec.note}</span>}
              {kpi.previous !== undefined && (
                <span className={`in-delta ${good === null ? "" : good ? "good" : "bad"}`}>
                  {delta !== null && delta !== 0 && (delta > 0 ? <ArrowUpRight size={13} /> : <ArrowDownRight size={13} />)}
                  {delta === null
                    ? t("in.delta.new")
                    : delta === 0
                      ? t("in.delta.flat")
                      : t("in.delta.vs", {
                          pct: `${delta > 0 ? "+" : ""}${delta}%`,
                          prev:
                            spec.format === "money" && spec.currency
                              ? money(kpi.previous ?? 0, spec.currency, language)
                              : number(kpi.previous, language),
                        })}
                </span>
              )}
            </div>
          );
        })}
    </div>
  );
}

export function MoneyPanel({ rows }: { rows: MoneyRow[] }) {
  const { t, language } = useI18n();
  if (rows.length === 0) return <p className="subtle in-empty">{t("in.money.none")}</p>;
  return (
    <div className="in-table-wrap">
      <table className="in-table">
        <thead>
          <tr>
            <th>{t("in.money.currency")}</th>
            <th>{t("in.money.invoiced")}</th>
            <th>{t("in.money.collected")}</th>
            <th>{t("in.money.rate")}</th>
            <th>{t("in.money.outstanding")}</th>
            <th>{t("in.money.overdue")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.currency}>
              <td>
                <strong>{row.currency}</strong>
              </td>
              <td>{money(row.invoiced.value, row.currency, language)}</td>
              <td>{money(row.collected.value, row.currency, language)}</td>
              <td>{percent(row.collection_rate, language)}</td>
              <td>{money(row.outstanding, row.currency, language)}</td>
              <td className={row.overdue ? "in-bad" : ""}>
                {money(row.overdue, row.currency, language)}
                {row.overdue_invoices > 0 && <small> · {t("in.money.invoices", { n: row.overdue_invoices })}</small>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ChartCard({ title, children, wide }: { title: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <section className={`panel in-chart${wide ? " wide" : ""}`}>
      <h3>{title}</h3>
      {children}
    </section>
  );
}

/** Lines over time: one series per key, labelled through `in.series.<key>`. */
export function TrendChart({
  data,
  keys,
  monthly,
  format,
}: {
  data: SeriesPoint[];
  keys: string[];
  monthly: boolean;
  format?: (value: number) => string;
}) {
  const { t, language } = useI18n();
  if (data.length === 0) return <p className="subtle in-empty">{t("in.chart.empty")}</p>;
  return (
    <div className="in-chart-box">
      <ResponsiveContainer height="100%" width="100%">
        <AreaChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="#e7ebea" vertical={false} />
          <XAxis
            dataKey="date"
            fontSize={11}
            minTickGap={18}
            tickFormatter={(value: string) => shortDate(value, language, monthly)}
            tickLine={false}
          />
          <YAxis allowDecimals={false} fontSize={11} tickFormatter={format} tickLine={false} width={format ? 72 : 36} />
          <Tooltip
            formatter={(value, name) => [format ? format(Number(value)) : number(Number(value), language), t(`in.series.${String(name)}` as MessageKey)]}
            labelFormatter={(label) => shortDate(String(label), language, monthly)}
          />
          <Legend formatter={(name) => t(`in.series.${String(name)}` as MessageKey)} iconSize={10} wrapperStyle={{ fontSize: 12 }} />
          {keys.map((key, index) => (
            <Area
              dataKey={key}
              fill={CHART_COLORS[index]}
              fillOpacity={0.12}
              key={key}
              stroke={CHART_COLORS[index]}
              strokeWidth={2}
              type="monotone"
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function DonutChart({ data, label }: { data: { key: string; count: number }[]; label: (key: string) => string }) {
  const { t, language } = useI18n();
  const rows = data.filter((row) => row.count > 0);
  if (rows.length === 0) return <p className="subtle in-empty">{t("in.chart.empty")}</p>;
  return (
    <div className="in-chart-box">
      <ResponsiveContainer height="100%" width="100%">
        <PieChart>
          <Pie data={rows.map((row) => ({ name: label(row.key), value: row.count }))} dataKey="value" innerRadius="55%" outerRadius="85%" paddingAngle={2}>
            {rows.map((row, index) => (
              <Cell fill={CHART_COLORS[index % CHART_COLORS.length]} key={row.key} />
            ))}
          </Pie>
          <Tooltip formatter={(value) => number(Number(value), language)} />
          <Legend iconSize={10} layout="vertical" verticalAlign="middle" align="right" wrapperStyle={{ fontSize: 12 }} />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}

export function HorizontalBars({ data, label }: { data: { key: string; count: number }[]; label: (key: string) => string }) {
  const { t, language } = useI18n();
  if (data.length === 0) return <p className="subtle in-empty">{t("in.chart.empty")}</p>;
  const rows = data.map((row) => ({ name: label(row.key), value: row.count }));
  return (
    <div className="in-chart-box" style={{ height: Math.max(160, rows.length * 34 + 30) }}>
      <ResponsiveContainer height="100%" width="100%">
        <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 16, left: 4, bottom: 4 }}>
          <CartesianGrid horizontal={false} stroke="#e7ebea" />
          <XAxis allowDecimals={false} fontSize={11} tickLine={false} type="number" />
          <YAxis dataKey="name" fontSize={12} tickLine={false} type="category" width={130} />
          <Tooltip formatter={(value) => number(Number(value), language)} />
          <Bar dataKey="value" fill={CHART_COLORS[0]} maxBarSize={22} name={t("in.series.count")} radius={[0, 4, 4, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

const FINDING_ICON = { high: ShieldAlert, medium: AlertTriangle, info: Info } as const;

export function Findings({ items }: { items: Finding[] }) {
  const { t } = useI18n();
  if (items.length === 0) return <p className="in-allclear">{t("in.findings.none")}</p>;
  return (
    <ul className="in-findings">
      {items.map((item) => {
        const Icon = FINDING_ICON[item.severity];
        return (
          <li className={`in-finding ${item.severity}`} key={item.key}>
            <Icon aria-hidden="true" size={17} />
            <div>
              <strong>{t(`in.finding.${item.key}` as MessageKey, { n: item.count })}</strong>
              <span>{t(`in.findingHelp.${item.key}` as MessageKey)}</span>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function Inventory({ items }: { items: InventoryItem[] }) {
  const { t, language } = useI18n();
  return (
    <div className="in-inventory">
      {items.map((item) => (
        <div key={item.key}>
          <span>{t(`in.inv.${item.key}` as MessageKey)}</span>
          <strong>{number(item.total, language)}</strong>
          <small>{t(`in.invActive.${item.key}` as MessageKey, { n: number(item.active, language) })}</small>
        </div>
      ))}
    </div>
  );
}

/** A plain link: the browser sends the session cookie and saves the CSV the API streams. */
export function ExportLink({ href, label }: { href: string; label: string }) {
  return (
    <a className="in-export" download href={href}>
      <Download aria-hidden="true" size={14} />
      {label}
    </a>
  );
}
