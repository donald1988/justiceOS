"use client";

import { useEffect, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { CheckCircle2, XCircle } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { dateTime, query, type ActivityPage, type Period } from "@/lib/insights";

import { ExportLink } from "./report-ui";

type Option = { id: string; name: string };

/** The audit trail with filters, paging and a CSV export of exactly what is filtered. */
export default function ActivityFeed({
  base,
  days,
  areas,
  people,
  organizations,
}: {
  /** e.g. /api/v1/insights/firm — the feed is `${base}/activity/`, the export `${base}/export/activity/`. */
  base: string;
  days: Period;
  areas: string[];
  people?: Option[];
  organizations?: Option[];
}) {
  const { t, tEnum, language } = useI18n();
  const [area, setArea] = useState("");
  const [outcome, setOutcome] = useState("");
  const [actor, setActor] = useState("");
  const [organization, setOrganization] = useState("");
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  // Wait for a pause in typing before searching, so each keystroke is not a request.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(typed.trim());
      setPage(1);
    }, 400);
    return () => window.clearTimeout(timer);
  }, [typed]);

  /** Any filter change goes back to the first page. (The parent remounts this per period.) */
  function pick(setter: (value: string) => void) {
    return (event: React.ChangeEvent<HTMLSelectElement>) => {
      setter(event.target.value);
      setPage(1);
    };
  }

  const filters = { days, area, outcome, actor, organization, q: search };
  const feed = useQuery({
    queryKey: ["insights-feed", base, filters, page],
    queryFn: () => apiRequest<ActivityPage>(`${base}/activity/${query({ ...filters, page })}`),
    placeholderData: keepPreviousData,
  });
  const data = feed.data;
  const pages = data ? Math.max(1, Math.ceil(data.count / data.page_size)) : 1;

  return (
    <section className="panel in-feed">
      <div className="in-feed-head">
        <h3>{t("in.feed.title")}</h3>
        <ExportLink href={`${base}/export/activity/${query(filters)}`} label={t("in.export.filtered")} />
      </div>
      <div className="in-filters">
        <input
          aria-label={t("in.feed.search")}
          onChange={(event) => setTyped(event.target.value)}
          placeholder={t("in.feed.search")}
          type="search"
          value={typed}
        />
        <select aria-label={t("in.feed.area")} onChange={pick(setArea)} value={area}>
          <option value="">{t("in.feed.allAreas")}</option>
          {areas.map((key) => (
            <option key={key} value={key}>
              {tEnum("auditArea", key)}
            </option>
          ))}
        </select>
        <select aria-label={t("in.feed.outcome")} onChange={pick(setOutcome)} value={outcome}>
          <option value="">{t("in.feed.allOutcomes")}</option>
          <option value="succeeded">{t("in.feed.succeeded")}</option>
          <option value="failed">{t("in.feed.failed")}</option>
        </select>
        {people && (
          <select aria-label={t("in.feed.person")} onChange={pick(setActor)} value={actor}>
            <option value="">{t("in.feed.everyone")}</option>
            {people.map((person) => (
              <option key={person.id} value={person.id}>
                {person.name}
              </option>
            ))}
          </select>
        )}
        {organizations && (
          <select
            aria-label={t("in.feed.organization")}
            onChange={pick(setOrganization)}
            value={organization}
          >
            <option value="">{t("in.feed.allOrganizations")}</option>
            {organizations.map((org) => (
              <option key={org.id} value={org.id}>
                {org.name}
              </option>
            ))}
          </select>
        )}
      </div>

      {feed.isError && <p className="empty-state">{t("in.failed")}</p>}
      {data && data.results.length === 0 && <p className="subtle in-empty">{t("in.feed.empty")}</p>}
      {data && data.results.length > 0 && (
        <div className="in-table-wrap">
          <table className="in-table in-feed-table">
            <thead>
              <tr>
                <th>{t("in.feed.when")}</th>
                {organizations && <th>{t("in.feed.organization")}</th>}
                <th>{t("in.feed.who")}</th>
                <th>{t("in.feed.what")}</th>
                <th>{t("in.feed.result")}</th>
                <th>{t("in.feed.ip")}</th>
              </tr>
            </thead>
            <tbody>
              {data.results.map((row) => (
                <tr key={row.id}>
                  <td className="in-nowrap">{dateTime(row.timestamp, language)}</td>
                  {organizations && <td>{row.organization || "—"}</td>}
                  <td>
                    {row.actor_name || t("in.feed.system")}
                    {row.actor_email && row.actor_email !== row.actor_name && <small>{row.actor_email}</small>}
                  </td>
                  <td>
                    <code>{row.action}</code>
                    <small>
                      {row.resource_type}
                      {row.sensitivity !== "INTERNAL" && ` · ${row.sensitivity.toLowerCase()}`}
                    </small>
                  </td>
                  <td>
                    {row.success ? (
                      <span className="in-ok">
                        <CheckCircle2 aria-hidden="true" size={14} /> {t("in.feed.succeeded")}
                      </span>
                    ) : (
                      <span className="in-bad">
                        <XCircle aria-hidden="true" size={14} /> {row.failure_reason || t("in.feed.failed")}
                      </span>
                    )}
                  </td>
                  <td className="in-nowrap">{row.ip_address || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.count > data.page_size && (
        <div className="in-pager">
          <button disabled={page <= 1} onClick={() => setPage(page - 1)} type="button">
            {t("in.feed.prev")}
          </button>
          <span>{t("in.feed.page", { page, pages, total: data.count })}</span>
          <button disabled={page >= pages} onClick={() => setPage(page + 1)} type="button">
            {t("in.feed.next")}
          </button>
        </div>
      )}
    </section>
  );
}
