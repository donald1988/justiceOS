"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, FolderKanban } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import PortalInvoices from "@/components/portal-invoices";
import type { PortalMatter } from "@/lib/types";

export default function PortalClientMattersPage() {
  const params = useParams<{ clientId: string }>();
  const { t, tEnum } = useI18n();
  const mattersQuery = useQuery({
    queryKey: ["portal-matters", params.clientId],
    queryFn: () => apiRequest<PortalMatter[]>(`/api/v1/client-portal/clients/${params.clientId}/matters/`),
  });

  const matters = mattersQuery.data ?? [];

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("portal.mattersEyebrow")}</p>
          <h1>{t("portal.mattersTitle")}</h1>
        </div>
      </section>

      <section className="panel matters-panel">
        <div className="panel-heading">
          <h2>{t("portal.matters")}</h2>
        </div>
        <div className="matter-list">
          {mattersQuery.isSuccess && matters.length === 0 && (
            <p className="empty-state">{t("portal.noMatters")}</p>
          )}
          {matters.map((matter) => (
            <Link
              className="matter-row"
              href={`/portal/clients/${params.clientId}/matters/${matter.id}`}
              key={matter.id}
            >
              <span className="matter-status" aria-hidden="true" />
              <div className="matter-info">
                <strong>
                  <FolderKanban size={14} aria-hidden="true" /> {matter.title}
                </strong>
                <span>
                  {matter.matter_number} <b>&middot;</b> {matter.stage || tEnum("matterStatus", matter.status)}
                </span>
              </div>
              <ChevronRight className="row-arrow" size={17} aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>

      <PortalInvoices clientId={params.clientId} />
    </>
  );
}
