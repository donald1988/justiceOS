"use client";

import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, Building2 } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import ConnectCodePanel from "@/components/connect-code-panel";
import MyConsultations from "@/components/my-consultations";
import PortalContracts from "@/components/portal-contracts";
import type { PortalClient } from "@/lib/types";

export default function PortalHomePage() {
  const { t } = useI18n();
  const clientsQuery = useQuery({
    queryKey: ["portal-clients"],
    queryFn: () => apiRequest<PortalClient[]>("/api/v1/client-portal/clients/"),
  });

  const clients = clientsQuery.data ?? [];
  const queryClient = useQueryClient();

  async function disconnect(client: PortalClient) {
    if (!window.confirm(t("portal.disconnectConfirm", { firm: client.organization_name }))) return;
    await apiRequest(`/api/v1/client-portal/clients/${client.id}/disconnect/`, { method: "POST" });
    await queryClient.invalidateQueries({ queryKey: ["portal-clients"] });
  }

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("portal.eyebrow")}</p>
          <h1>{t("portal.title")}</h1>
          <p className="subtle">{t("portal.lead")}</p>
        </div>
      </section>

      <PortalContracts />

      <ConnectCodePanel />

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
            <div className="portal-firm-row" key={client.id}>
              <Link className="matter-row" href={`/portal/clients/${client.id}`}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>
                    <Building2 size={14} aria-hidden="true" /> {client.organization_name}
                  </strong>
                  <span className="client-meta">{client.display_name}</span>
                </div>
                <ChevronRight className="row-arrow" size={17} aria-hidden="true" />
              </Link>
              <button className="small-button" onClick={() => void disconnect(client)} type="button">
                {t("portal.disconnect")}
              </button>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
