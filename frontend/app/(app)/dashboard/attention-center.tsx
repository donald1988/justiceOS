"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight, CircleAlert, Info } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { NextBestAction, NextBestActionPriority } from "@/lib/types";

const PRIORITY_META: Record<NextBestActionPriority, { icon: typeof Info; className: string }> = {
  CRITICAL: { icon: AlertTriangle, className: "priority-critical" },
  HIGH: { icon: CircleAlert, className: "priority-high" },
  NORMAL: { icon: Info, className: "priority-normal" },
};

export default function AttentionCenter() {
  const { t, tEnum } = useI18n();
  const actionsQuery = useQuery({
    queryKey: ["attention-actions"],
    queryFn: () => apiRequest<NextBestAction[]>("/api/v1/attention/actions/"),
  });

  const actions = actionsQuery.data ?? [];

  return (
    <section className="panel matters-panel attention-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">{t("att.eyebrow")}</p>
          <h2>{t("att.title")}</h2>
        </div>
      </div>
      <div className="attention-list">
        {actions.length === 0 && (
          <p className="empty-state">{t("att.empty")}</p>
        )}
        {actions.map((action) => {
          const meta = PRIORITY_META[action.priority];
          const Icon = meta.icon;
          return (
            <Link
              className="attention-row"
              href={`/matters/${action.matter_id}`}
              key={`${action.source}`}
            >
              <span className={`priority-pill ${meta.className}`}>
                <Icon size={12} aria-hidden="true" /> {tEnum("priority", action.priority)}
              </span>
              <div className="attention-info">
                <strong>{action.title}</strong>
                <span>
                  {action.matter_title} <b>&middot;</b> {action.reason}
                </span>
              </div>
              <span className="attention-action">
                {action.recommended_action} <ArrowRight size={14} aria-hidden="true" />
              </span>
            </Link>
          );
        })}
      </div>
    </section>
  );
}
