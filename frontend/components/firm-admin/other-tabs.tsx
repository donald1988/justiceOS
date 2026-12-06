"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Mail, RotateCcw, ShieldCheck, ShieldOff, XCircle } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import {
  defaultRoleId,
  type AdminInvitation,
  type AdminOverview,
  type AdminRole,
  type AuditEvent,
  type ComplianceReport,
} from "@/lib/firm-admin";
import { useI18n, type MessageKey } from "@/lib/i18n";

function useRunner() {
  const { t } = useI18n();
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(action: () => Promise<unknown>, message?: string) {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await action();
      if (message) setNotice(message);
      return true;
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("fa.failed"));
      return false;
    } finally {
      setBusy(false);
    }
  }
  const messages = (
    <>
      {notice && <p className="service-notice" role="status">{notice}</p>}
      {error && <p className="field-error">{error}</p>}
    </>
  );
  return { run, busy, messages };
}

// --- invitations ------------------------------------------------------------------------------

export function InvitationsTab({ overview, roles }: { overview: AdminOverview; roles: AdminRole[] }) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const { run, busy, messages } = useRunner();
  const invitationsQuery = useQuery({
    queryKey: ["admin-invitations"],
    queryFn: () => apiRequest<AdminInvitation[]>("/api/v1/organizations/admin/invitations/"),
  });
  const assignable = roles.filter((role) => !role.is_owner || overview.is_owner);
  const [email, setEmail] = useState("");
  const [roleId, setRoleId] = useState("");
  const chosenRole = roleId || defaultRoleId(assignable);

  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["admin-invitations"] }),
      queryClient.invalidateQueries({ queryKey: ["admin-overview"] }),
    ]);

  const send = (address: string, role: string, message: string) =>
    run(async () => {
      await apiRequest("/api/v1/organizations/admin/invitations/", { method: "POST", body: { email: address, role_id: role } });
      await refresh();
    }, message);

  const invitations = invitationsQuery.data ?? [];
  return (
    <div className="admin-tab">
      <section className="panel">
        <div className="panel-heading">
          <h2>
            <Mail size={16} aria-hidden="true" /> {t("fa.inv.title")}
          </h2>
        </div>
        <p className="subtle small-note">{t("fa.inv.lead")}</p>
        <form
          className="admin-inline-form"
          onSubmit={(event) => {
            event.preventDefault();
            void send(email, chosenRole, t("fa.inv.sent", { email })).then((ok) => ok && setEmail(""));
          }}
        >
          <input aria-label={t("fa.add.email")} className="text-input" onChange={(e) => setEmail(e.target.value)} placeholder="name@firm.com" required type="email" value={email} />
          <select aria-label={t("fa.members.role")} className="text-input" onChange={(e) => setRoleId(e.target.value)} value={chosenRole}>
            {assignable.map((role) => (
              <option key={role.id} value={role.id}>{role.name}</option>
            ))}
          </select>
          <button className="new-button" disabled={busy || !email} type="submit">{t("fa.inv.send")}</button>
        </form>
        {messages}
      </section>
      <section className="panel">
        <div className="admin-table" role="table">
          {invitations.length === 0 && <p className="empty-state">{t("fa.inv.none")}</p>}
          {invitations.map((invitation) => (
            <div className={`admin-row${invitation.is_expired ? " inactive" : ""}`} key={invitation.id} role="row">
              <div className="admin-cell grow" role="cell">
                <strong>{invitation.email}</strong>
                <span className="subtle small-note">
                  {t("fa.inv.by", { name: invitation.invited_by, date: new Date(invitation.created_at).toLocaleDateString() })}
                </span>
              </div>
              <div className="admin-cell" role="cell">{invitation.role.name}</div>
              <div className="admin-cell small subtle" role="cell">
                {invitation.is_expired
                  ? t("fa.inv.expired")
                  : t("fa.inv.expires", { date: new Date(invitation.expires_at).toLocaleDateString() })}
              </div>
              <div className="admin-cell actions" role="cell">
                <button
                  className="small-button"
                  disabled={busy}
                  onClick={() => void send(invitation.email, invitation.role.id, t("fa.inv.resent", { email: invitation.email }))}
                  type="button"
                >
                  <RotateCcw size={13} aria-hidden="true" /> {t("fa.inv.resend")}
                </button>
                {!invitation.is_expired && (
                  <button
                    className="small-button"
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        await apiRequest(`/api/v1/organizations/admin/invitations/${invitation.id}/`, { method: "DELETE" });
                        await refresh();
                      }, t("fa.inv.revoked"))
                    }
                    type="button"
                  >
                    <XCircle size={13} aria-hidden="true" /> {t("fa.inv.revoke")}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

// --- security ---------------------------------------------------------------------------------

export function SecurityTab({ overview }: { overview: AdminOverview }) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const { run, busy, messages } = useRunner();
  const canManage = overview.capabilities.manage_security;

  const setPolicy = (requireMfa: boolean) =>
    run(async () => {
      await apiRequest("/api/v1/organizations/admin/security/", { method: "PUT", body: { require_mfa: requireMfa } });
      await queryClient.invalidateQueries({ queryKey: ["admin-overview"] });
      await queryClient.invalidateQueries({ queryKey: ["admin-compliance"] });
    }, requireMfa ? t("fa.sec.enabled") : t("fa.sec.disabled"));

  return (
    <div className="admin-tab">
      <section className="panel">
        <div className="panel-heading">
          <h2>
            <ShieldCheck size={16} aria-hidden="true" /> {t("fa.sec.mfaTitle")}
          </h2>
        </div>
        <p>{t("fa.sec.mfaLead")}</p>
        <p className={overview.require_mfa ? "service-notice" : "subtle"}>
          {overview.require_mfa ? t("fa.sec.mfaOn") : t("fa.sec.mfaOff")}
        </p>
        {!overview.i_have_mfa && (
          <p className="field-error">
            {t("fa.sec.youFirst")} <Link href="/account/security">{t("fa.sec.setupMine")}</Link>
          </p>
        )}
        {canManage && (
          <button
            className={overview.require_mfa ? "small-button" : "new-button"}
            disabled={busy || (!overview.require_mfa && !overview.i_have_mfa)}
            onClick={() => void setPolicy(!overview.require_mfa)}
            type="button"
          >
            {overview.require_mfa ? (
              <>
                <ShieldOff size={14} aria-hidden="true" /> {t("fa.sec.turnOff")}
              </>
            ) : (
              <>
                <ShieldCheck size={14} aria-hidden="true" /> {t("fa.sec.turnOn")}
              </>
            )}
          </button>
        )}
        {messages}
      </section>
      <section className="panel">
        <h2>{t("fa.sec.practicesTitle")}</h2>
        <ul className="admin-checklist">
          <li>{t("fa.sec.practice1")}</li>
          <li>{t("fa.sec.practice2")}</li>
          <li>{t("fa.sec.practice3")}</li>
          <li>{t("fa.sec.practice4")}</li>
        </ul>
      </section>
    </div>
  );
}

// --- compliance -------------------------------------------------------------------------------

const LICENCE_BADGE: Record<string, string> = {
  valid: "ok",
  expiring: "warn",
  expired: "danger",
  pending: "warn",
  missing: "danger",
};

export function ComplianceTab() {
  const { t } = useI18n();
  const reportQuery = useQuery({
    queryKey: ["admin-compliance"],
    queryFn: () => apiRequest<ComplianceReport>("/api/v1/organizations/admin/compliance/"),
  });
  const report = reportQuery.data;
  if (!report) return <p className="empty-state">{t("fa.loading")}</p>;
  const issues = report.people.filter((person) => person.licence !== "valid" || !person.has_mfa).length;

  return (
    <div className="admin-tab">
      <section className="panel">
        <div className="panel-heading">
          <h2>{t("fa.comp.licencesTitle")}</h2>
        </div>
        <p className="subtle small-note">{t("fa.comp.licencesLead", { days: report.expiry_warning_days })}</p>
        <p className={issues ? "field-error" : "service-notice"}>
          {issues ? (
            <>
              <AlertTriangle size={14} aria-hidden="true" /> {t("fa.comp.issues", { count: issues })}
            </>
          ) : (
            <>
              <CheckCircle2 size={14} aria-hidden="true" /> {t("fa.comp.allGood")}
            </>
          )}
        </p>
        <div className="admin-table" role="table">
          {report.people.map((person) => (
            <div className="admin-row" key={person.membership_id} role="row">
              <div className="admin-cell grow" role="cell">
                <strong>{person.name}</strong>
                <span className="subtle small-note">
                  {person.role}
                  {person.profession && ` · ${person.profession}`}
                </span>
              </div>
              <div className="admin-cell" role="cell">
                <span className={`badge ${LICENCE_BADGE[person.licence]}`}>
                  {t(`fa.licence.${person.licence}` as MessageKey)}
                </span>
                {person.credentials.map((credential, index) => (
                  <span className="subtle small-note credential-line" key={index}>
                    {credential.type}
                    {credential.jurisdiction && ` · ${credential.jurisdiction}`}
                    {credential.expires_at && ` · ${t("fa.comp.expires", { date: new Date(credential.expires_at).toLocaleDateString() })}`}
                  </span>
                ))}
              </div>
              <div className="admin-cell small" role="cell">
                <span className={`badge ${person.has_mfa ? "ok" : report.require_mfa ? "danger" : "warn"}`}>
                  {person.has_mfa ? "2FA" : t("fa.noMfa")}
                </span>
              </div>
            </div>
          ))}
        </div>
        <p className="subtle small-note">{t("fa.comp.licenceHint")}</p>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <h2>{t("fa.comp.wallsTitle")}</h2>
        </div>
        <p className="subtle small-note">{t("fa.comp.wallsLead")}</p>
        {report.ethical_walls.length === 0 && <p className="empty-state">{t("fa.comp.noWalls")}</p>}
        <div className="admin-table" role="table">
          {report.ethical_walls.map((wall) => (
            <div className="admin-row" key={wall.id} role="row">
              <div className="admin-cell grow" role="cell">
                <Link href={`/matters/${wall.matter_id}`}>
                  <strong>{wall.matter}</strong>
                </Link>
                <span className="subtle small-note">{wall.reason}</span>
              </div>
              <div className="admin-cell" role="cell">
                {t("fa.comp.screened", { names: wall.screened.join(", ") || "—" })}
              </div>
              <div className="admin-cell small subtle" role="cell">
                {new Date(wall.created_at).toLocaleDateString()}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

// --- audit ------------------------------------------------------------------------------------

const AREAS = ["organization", "auth", "user", "client", "matter", "document", "contract", "billing", "ai"];

export function AuditTab() {
  const { t } = useI18n();
  const [area, setArea] = useState("");
  const eventsQuery = useQuery({
    queryKey: ["admin-audit", area],
    queryFn: () => apiRequest<AuditEvent[]>(`/api/v1/audit-events/${area ? `?area=${area}` : ""}`),
  });
  return (
    <div className="admin-tab">
      <section className="panel">
        <div className="panel-heading">
          <h2>{t("fa.audit.title")}</h2>
          <select aria-label={t("fa.audit.area")} className="text-input audit-filter" onChange={(e) => setArea(e.target.value)} value={area}>
            <option value="">{t("fa.audit.all")}</option>
            {AREAS.map((key) => (
              <option key={key} value={key}>{t(`fa.audit.area.${key}` as MessageKey)}</option>
            ))}
          </select>
        </div>
        <p className="subtle small-note">{t("fa.audit.lead")}</p>
        <div className="admin-table" role="table">
          {eventsQuery.isSuccess && eventsQuery.data.length === 0 && <p className="empty-state">{t("fa.audit.none")}</p>}
          {eventsQuery.data?.map((event) => (
            <div className="admin-row" key={event.id} role="row">
              <div className="admin-cell small subtle" role="cell">{new Date(event.timestamp).toLocaleString()}</div>
              <div className="admin-cell grow" role="cell">
                <code className={event.success ? "" : "audit-failed"}>{event.action}</code>
              </div>
              <div className="admin-cell" role="cell">{event.actor_name || t("fa.audit.system")}</div>
              <div className="admin-cell small subtle" role="cell">{event.ip_address ?? ""}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
