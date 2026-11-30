"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { Matter, MatterDocument } from "@/lib/types";
import MessagesPanel from "@/components/messages-panel";

import AIPanel from "./ai-panel";
import CourtPrepPanel from "./court-prep-panel";
import DeadlinesPanel from "./deadlines-panel";

export default function MatterDetailPage() {
  const params = useParams<{ matterId: string }>();
  const { t, tEnum } = useI18n();
  const matterQuery = useQuery({
    queryKey: ["matter", params.matterId],
    queryFn: () => apiRequest<Matter>(`/api/v1/matters/${params.matterId}/`),
  });
  const documentsQuery = useQuery({
    queryKey: ["documents", params.matterId],
    queryFn: () => apiRequest<MatterDocument[]>("/api/v1/documents/"),
  });

  const matter = matterQuery.data;
  const documents = documentsQuery.data?.filter((document) => document.matter === params.matterId) ?? [];

  if (matterQuery.isLoading) return <p className="empty-state">{t("ws.loadingMatter")}</p>;
  if (matterQuery.isError || !matter) return <p className="empty-state">{t("ws.matterNotFound")}</p>;

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{matter.matter_number}</p>
          <h1>{matter.title}</h1>
          <p className="subtle">
            {tEnum("matterStatus", matter.status)} <b>&middot;</b>{" "}
            {t("matter.priority", { priority: tEnum("priority", matter.priority).toLowerCase() })}
          </p>
        </div>
      </section>

      <section className="panel matters-panel">
        <div className="panel-heading">
          <h2>{t("matter.documents")}</h2>
        </div>
        <div className="matter-list">
          {documents.length === 0 && <p className="empty-state">{t("matter.noDocuments")}</p>}
          {documents.map((document) => (
            <article className="matter-row" key={document.id}>
              <span className="matter-status" aria-hidden="true" />
              <div className="matter-info">
                <strong>{document.title}</strong>
                <span>
                  {tEnum("docCategory", document.category)} <b>&middot;</b>{" "}
                  {tEnum("processing", document.latest_version?.processing_status ?? "PENDING")}
                </span>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="dashboard-grid lower-grid">
        <AIPanel matterId={params.matterId} />
        <DeadlinesPanel matterId={params.matterId} />
      </section>

      <section className="dashboard-grid lower-grid">
        <MessagesPanel
          apiPath={`/api/v1/matters/${params.matterId}/messages/`}
          placeholder={t("matter.messagePlaceholder")}
          queryKey={["matter-messages", params.matterId]}
          viewerIsClient={false}
        />
        <CourtPrepPanel matterId={params.matterId} />
      </section>
    </>
  );
}
