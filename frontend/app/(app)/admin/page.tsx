"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import MembersTab from "@/components/firm-admin/members-tab";
import { AuditTab, ComplianceTab, InvitationsTab, SecurityTab } from "@/components/firm-admin/other-tabs";
import RolesTab from "@/components/firm-admin/roles-tab";
import FirmInsights from "@/components/insights/firm-insights";
import { apiRequest, ApiError } from "@/lib/api-client";
import type { AdminOverview, AdminRole, PermissionGroup, RolePreset } from "@/lib/firm-admin";
import { useI18n, type MessageKey } from "@/lib/i18n";

type Tab = "overview" | "members" | "invitations" | "roles" | "security" | "compliance" | "audit";

/** Firm administration: the workspace overview (KPIs, charts, audit findings), seats and members, invitations, roles and permissions, security policy,
 * professional compliance and the audit log. Every rule is enforced by the API as well. */
export default function FirmAdminPage() {
  const { t } = useI18n();
  // null until chosen: administrators with audit access land on the overview.
  const [chosenTab, setTab] = useState<Tab | null>(null);
  const overviewQuery = useQuery({
    queryKey: ["admin-overview"],
    queryFn: () => apiRequest<AdminOverview>("/api/v1/organizations/admin/overview/"),
    retry: false,
  });
  const rolesQuery = useQuery({
    queryKey: ["admin-roles"],
    queryFn: () =>
      apiRequest<{ roles: AdminRole[]; catalog: PermissionGroup[]; presets: RolePreset[] }>(
        "/api/v1/organizations/admin/roles/"
      ),
    enabled: overviewQuery.isSuccess,
  });

  if (overviewQuery.isError) {
    const denied = overviewQuery.error instanceof ApiError && overviewQuery.error.status === 403;
    return <p className="empty-state">{denied ? t("fa.denied") : t("fa.failed")}</p>;
  }
  const overview = overviewQuery.data;
  if (!overview || !rolesQuery.data) return <p className="empty-state">{t("fa.loading")}</p>;
  const { roles, catalog, presets } = rolesQuery.data;
  const caps = overview.capabilities;
  const tab: Tab = chosenTab ?? (caps.view_audit ? "overview" : "members");

  const tabs: { key: Tab; visible: boolean }[] = [
    { key: "overview", visible: caps.view_audit },
    { key: "members", visible: true },
    { key: "invitations", visible: caps.manage_members },
    { key: "roles", visible: true },
    { key: "security", visible: true },
    { key: "compliance", visible: true },
    { key: "audit", visible: caps.view_audit },
  ];

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("fa.eyebrow")}</p>
          <h1>{t("fa.title", { firm: overview.organization.name })}</h1>
          <p className="subtle">{t("fa.lead")}</p>
        </div>
      </section>

      <nav aria-label={t("fa.title", { firm: overview.organization.name })} className="admin-tabs" role="tablist">
        {tabs
          .filter((item) => item.visible)
          .map((item) => (
            <button
              aria-selected={tab === item.key}
              className={tab === item.key ? "active" : ""}
              key={item.key}
              onClick={() => setTab(item.key)}
              role="tab"
              type="button"
            >
              {t(`fa.tab.${item.key}` as MessageKey)}
            </button>
          ))}
      </nav>

      {tab === "overview" && <FirmInsights />}
      {tab === "members" && <MembersTab overview={overview} roles={roles} />}
      {tab === "invitations" && <InvitationsTab overview={overview} roles={roles} />}
      {tab === "roles" && <RolesTab catalog={catalog} overview={overview} presets={presets} roles={roles} />}
      {tab === "security" && <SecurityTab overview={overview} />}
      {tab === "compliance" && <ComplianceTab />}
      {tab === "audit" && <AuditTab />}
    </>
  );
}
