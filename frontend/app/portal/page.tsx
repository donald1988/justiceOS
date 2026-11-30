"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Building2 } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import MyConsultations from "@/components/my-consultations";
import type { PortalClient } from "@/lib/types";

export default function PortalHomePage() {
  const { t } = useI18n();
  const clientsQuery = useQuery({
    queryKey: ["portal-clients"],
    queryFn: () => apiRequest<PortalClient[]>("/api/v1/client-portal/clients/"),
  });

  const clients = clientsQuery.data ?? [];

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("portal.eyebrow")}</p>
          <h1>{t("portal.title")}</h1>
          <p className="subtle">{t("portal.lead")}</p>
        </div>
      </section>

      <MyConsultations />

      <section className="panel matters-panel">
        <div className="panel-heading">
          <h2>{t("portal.linked")}</h2>
        </div>
        <div className="matter-list">
          {clientsQuery.isSuccess && clients.length === 0 && (
            <p className="empty-state">{t("portal.noLinked")}</p>
          )}
          {clients.map((client) => (
            <Link className="matter-row" href={`/portal/clients/${client.id}`} key={client.id}>
              <span className="matter-status" aria-hidden="true" />
              <div className="matter-info">
                <strong>
                  <Building2 size={14} aria-hidden="true" /> {client.display_name}
                </strong>
              </div>
              <ChevronRight className="row-arrow" size={17} aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>
    </>
  );
}
