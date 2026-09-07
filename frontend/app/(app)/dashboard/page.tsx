"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Clock3 } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import type { Client, Matter } from "@/lib/types";

import AttentionCenter from "./attention-center";

export default function DashboardPage() {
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
          <p className="eyebrow">Overview</p>
          <h1>Your practice, in focus.</h1>
          <p className="subtle">Here is what needs your attention across your matters and clients.</p>
        </div>
      </section>

      <section className="metric-row" aria-label="Practice summary">
        <article className="metric">
          <span className="metric-label">Open matters</span>
          <strong>{openMatters.length}</strong>
          <span className="metric-note">{matters.length} total</span>
        </article>
        <article className="metric">
          <span className="metric-label">Clients</span>
          <strong>{clients.length}</strong>
          <span className="metric-note">Across your organization</span>
        </article>
      </section>

      <AttentionCenter />

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">Matter work</p>
              <h2>Recent matters</h2>
            </div>
            <Link href="/matters">
              View all <ChevronRight size={16} aria-hidden="true" />
            </Link>
          </div>
          <div className="matter-list">
            {matters.length === 0 && <p className="empty-state">No matters yet. Create your first matter.</p>}
            {matters.slice(0, 6).map((matter) => (
              <Link className="matter-row" href={`/matters/${matter.id}`} key={matter.id}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{matter.title}</strong>
                  <span>
                    {matter.matter_number} <b>&middot;</b> {matter.stage || matter.status}
                  </span>
                </div>
                <span className="due">
                  <Clock3 size={14} aria-hidden="true" />
                  {matter.priority}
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
