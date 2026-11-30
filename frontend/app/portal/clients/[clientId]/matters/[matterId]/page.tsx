"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Download, FileText } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { PortalDocument, PortalMatter } from "@/lib/types";
import MessagesPanel from "@/components/messages-panel";

export default function PortalMatterDetailPage() {
  const params = useParams<{ clientId: string; matterId: string }>();
  const { t, tEnum } = useI18n();
  const matterQuery = useQuery({
    queryKey: ["portal-matter", params.clientId, params.matterId],
    queryFn: () =>
      apiRequest<PortalMatter>(`/api/v1/client-portal/clients/${params.clientId}/matters/${params.matterId}/`),
  });
  const documentsQuery = useQuery({
    queryKey: ["portal-documents", params.clientId, params.matterId],
    queryFn: () =>
      apiRequest<PortalDocument[]>(
        `/api/v1/client-portal/clients/${params.clientId}/matters/${params.matterId}/documents/`
      ),
  });

  const matter = matterQuery.data;
  const documents = documentsQuery.data ?? [];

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
            {matter.practice_area ?? t("portal.generalPractice")}
          </p>
        </div>
      </section>

      <section className="panel matters-panel">
        <div className="panel-heading">
          <h2>{t("portal.sharedDocs")}</h2>
        </div>
        <div className="matter-list">
          {documents.length === 0 && <p className="empty-state">{t("portal.noDocs")}</p>}
          {documents.map((document) => (
            <article className="matter-row" key={document.id}>
              <span className="matter-status" aria-hidden="true" />
              <div className="matter-info">
                <strong>
                  <FileText size={14} aria-hidden="true" /> {document.title}
                </strong>
                <span>
                  {tEnum("docCategory", document.category)}
                  {document.latest_version && (
                    <>
                      {" "}
                      <b>&middot;</b> {document.latest_version.original_filename}
                    </>
                  )}
                </span>
              </div>
              {document.latest_version?.processing_status === "AVAILABLE" && (
                <a
                  className="small-button"
                  href={`/api/v1/client-portal/clients/${params.clientId}/documents/${document.id}/download/`}
                  title={t("ws.download")}
                >
                  <Download size={14} aria-hidden="true" />
                </a>
              )}
            </article>
          ))}
        </div>
      </section>

      <MessagesPanel
        apiPath={`/api/v1/client-portal/clients/${params.clientId}/matters/${params.matterId}/messages/`}
        placeholder={t("portal.messagePlaceholder")}
        queryKey={["portal-matter-messages", params.clientId, params.matterId]}
        viewerIsClient
      />
    </>
  );
}
