"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, FolderKanban } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import type { PortalMatter } from "@/lib/types";

export default function PortalClientMattersPage() {
  const params = useParams<{ clientId: string }>();
  const mattersQuery = useQuery({
    queryKey: ["portal-matters", params.clientId],
    queryFn: () => apiRequest<PortalMatter[]>(`/api/v1/client-portal/clients/${params.clientId}/matters/`),
  });

  const matters = mattersQuery.data ?? [];

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">Your matters</p>
          <h1>Matters shared with you</h1>
        </div>
      </section>

      <section className="panel matters-panel">
        <div className="panel-heading">
          <h2>Matters</h2>
        </div>
        <div className="matter-list">
          {mattersQuery.isSuccess && matters.length === 0 && (
            <p className="empty-state">No matters have been shared with you yet.</p>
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
                  {matter.matter_number} <b>&middot;</b> {matter.stage || matter.status}
                </span>
              </div>
              <ChevronRight className="row-arrow" size={17} aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>
    </>
  );
}
