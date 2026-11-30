"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Clock3 } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { Client, Matter } from "@/lib/types";

import AttentionCenter from "./attention-center";

export default function DashboardPage() {
  const { t, tEnum } = useI18n();
  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: () => apiRequest<Matter[]>("/api/v1/matters/"),
  });
  const clientsQuery = useQuery({
    queryKey: ["clients"],
    queryFn: () => apiRequest<Client[]>("/api/v1/clients/"),
  });

  const matters = mattersQuery.data ?? [];
  const clients = clientsQuery.data ?? [];
  const openMatters = matters.filter((matter) => matter.status === "OPEN");

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("dash.eyebrow")}</p>
          <h1>{t("dash.title")}</h1>
          <p className="subtle">{t("dash.lead")}</p>
        </div>
      </section>

      <section className="metric-row" aria-label={t("dash.summary")}>
        <article className="metric">
          <span className="metric-label">{t("dash.openMatters")}</span>
          <strong>{openMatters.length}</strong>
          <span className="metric-note">{t("dash.total", { count: matters.length })}</span>
        </article>
        <article className="metric">
          <span className="metric-label">{t("dash.clients")}</span>
          <strong>{clients.length}</strong>
          <span className="metric-note">{t("dash.acrossOrg")}</span>
        </article>
      </section>

      <AttentionCenter />

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">{t("dash.matterWork")}</p>
              <h2>{t("dash.recentMatters")}</h2>
            </div>
            <Link href="/matters">
              {t("dash.viewAll")} <ChevronRight size={16} aria-hidden="true" />
            </Link>
          </div>
          <div className="matter-list">
            {matters.length === 0 && <p className="empty-state">{t("dash.noMatters")}</p>}
            {matters.slice(0, 6).map((matter) => (
              <Link className="matter-row" href={`/matters/${matter.id}`} key={matter.id}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{matter.title}</strong>
                  <span>
                    {matter.matter_number} <b>&middot;</b> {matter.stage || tEnum("matterStatus", matter.status)}
                  </span>
                </div>
                <span className="due">
                  <Clock3 size={14} aria-hidden="true" />
                  {tEnum("priority", matter.priority)}
                </span>
                <ChevronRight className="row-arrow" size={17} aria-hidden="true" />
              </Link>
            ))}
          </div>
        </section>
      </section>
    </>
  );
}
