"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, KeyRound, LogOut, RefreshCw, ShieldAlert, ShieldCheck, UserMinus, UserPlus } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import {
  defaultRoleId,
  generateTemporaryPassword,
  type AdminMember,
  type AdminOverview,
  type AdminRole,
} from "@/lib/firm-admin";
import { useI18n } from "@/lib/i18n";

export default function MembersTab({ overview, roles }: { overview: AdminOverview; roles: AdminRole[] }) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const membersQuery = useQuery({
    queryKey: ["admin-members"],
    queryFn: () => apiRequest<AdminMember[]>("/api/v1/organizations/admin/members/"),
  });
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [offboarding, setOffboarding] = useState<AdminMember | null>(null);
  const [transferTo, setTransferTo] = useState("");

  const members = membersQuery.data ?? [];
  const active = members.filter((member) => member.is_active);
  const caps = overview.capabilities;
  const { used, pending_invitations: pending, limit } = overview.seats;
  const assignable = roles.filter((role) => !role.is_owner || overview.is_owner);

  async function run(action: () => Promise<unknown>, message?: string) {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await action();
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["admin-members"] }),
        queryClient.invalidateQueries({ queryKey: ["admin-overview"] }),
        queryClient.invalidateQueries({ queryKey: ["admin-roles"] }),
      ]);
      if (message) setNotice(message);
      return true;
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("fa.failed"));
      return false;
    } finally {
      setBusy(false);
    }
  }

  const memberAction = (member: AdminMember, action: string, body?: object, message?: string) =>
    run(
      () => apiRequest(`/api/v1/organizations/admin/members/${member.id}/${action}/`, { method: "POST", body: body ?? {} }),
      message
    );

  return (
    <div className="admin-tab">
      <section className="panel">
        <div className="seat-summary">
          <div>
            <strong>{t("fa.seats.title")}</strong>
            <p className="subtle small-note">
              {t("fa.seats.plan", { plan: overview.seats.plan_name })}
            </p>
          </div>
          <div className="seat-numbers">
            <span>
              <b>{used}</b> {t("fa.seats.used")}
            </span>
            {pending > 0 && (
              <span>
                <b>{pending}</b> {t("fa.seats.pending")}
              </span>
            )}
            <span>
              {limit === null ? t("fa.seats.unlimited") : t("fa.seats.limit", { limit })}
            </span>
          </div>
        </div>
        {limit !== null && (
          <div aria-hidden="true" className="seat-bar">
            <span style={{ width: `${Math.min(100, ((used + pending) / Math.max(limit, 1)) * 100)}%` }} />
          </div>
        )}
      </section>

      {caps.manage_members && <AddMember onDone={(message) => run(async () => undefined, message)} roles={assignable} />}

      <section className="panel">
        <div className="panel-heading">
          <h2>{t("fa.members.title", { count: active.length })}</h2>
        </div>
        {notice && <p className="service-notice" role="status">{notice}</p>}
        {error && <p className="field-error">{error}</p>}
        <div className="admin-table" role="table">
          {members.map((member) => (
            <div className={`admin-row${member.is_active ? "" : " inactive"}`} key={member.id} role="row">
              <div className="admin-cell grow" role="cell">
                <strong>
                  {member.name}
                  {member.is_me && <span className="tag">{t("fa.you")}</span>}
                  {!member.is_active && <span className="tag muted">{t("fa.deactivated")}</span>}
                </strong>
                <span className="subtle small-note">{member.email}</span>
              </div>
              <div className="admin-cell" role="cell">
                {caps.assign_roles && member.is_active ? (
                  <select
                    aria-label={t("fa.members.role")}
                    className="text-input"
                    disabled={busy || (member.role.key === "firm_owner" && !overview.is_owner)}
                    onChange={(event) =>
                      void run(
                        () =>
                          apiRequest(`/api/v1/organizations/admin/members/${member.id}/`, {
                            method: "PATCH",
                            body: { role_id: event.target.value },
                          }),
                        t("fa.members.roleChanged", { name: member.name })
                      )
                    }
                    value={member.role.id}
                  >
                    {roles
                      .filter((role) => assignable.includes(role) || role.id === member.role.id)
                      .map((role) => (
                        <option key={role.id} value={role.id}>
                          {role.name}
                        </option>
                      ))}
                  </select>
                ) : (
                  <span>{member.role.name}</span>
                )}
              </div>
              <div className="admin-cell small" role="cell">
                {member.has_mfa ? (
                  <span className="badge ok">
                    <ShieldCheck size={12} aria-hidden="true" /> 2FA
                  </span>
                ) : (
                  <span className={`badge ${overview.require_mfa ? "danger" : "warn"}`}>
                    <ShieldAlert size={12} aria-hidden="true" /> {t("fa.noMfa")}
                  </span>
                )}
              </div>
              <div className="admin-cell small subtle" role="cell">
                {member.last_login ? new Date(member.last_login).toLocaleDateString() : t("fa.never")}
                <br />
                {t("fa.members.matters", { count: member.open_matters })}
              </div>
              <div className="admin-cell actions" role="cell">
                {member.is_active && !member.is_me && caps.manage_members && (
                  <button
                    className="small-button"
                    disabled={busy}
                    onClick={() => {
                      setOffboarding(member);
                      setTransferTo("");
                    }}
                    type="button"
                  >
                    <UserMinus size={13} aria-hidden="true" /> {t("fa.members.deactivate")}
                  </button>
                )}
                {!member.is_active && caps.manage_members && (
                  <button
                    className="small-button"
                    disabled={busy}
                    onClick={() => void memberAction(member, "reactivate", {}, t("fa.members.reactivated", { name: member.name }))}
                    type="button"
                  >
                    <RefreshCw size={13} aria-hidden="true" /> {t("fa.members.reactivate")}
                  </button>
                )}
                {member.is_active && caps.manage_security && member.active_sessions > 0 && (
                  <button
                    className="small-button"
                    disabled={busy}
                    onClick={() => {
                      if (window.confirm(t("fa.members.signOutConfirm", { name: member.name })))
                        void memberAction(member, "sign-out", {}, t("fa.members.signedOut", { name: member.name }));
                    }}
                    title={t("fa.members.sessions", { count: member.active_sessions })}
                    type="button"
                  >
                    <LogOut size={13} aria-hidden="true" /> {t("fa.members.signOut")}
                  </button>
                )}
              </div>
              {offboarding?.id === member.id && (
                <div className="offboarding" role="cell">
                  <p>
                    <strong>{t("fa.off.title", { name: member.name })}</strong>
                  </p>
                  <ul className="subtle small-note">
                    <li>{t("fa.off.seat")}</li>
                    <li>{t("fa.off.sessions")}</li>
                    <li>{t("fa.off.history")}</li>
                  </ul>
                  {member.open_matters > 0 && (
                    <>
                      <label className="field-label" htmlFor={`transfer-${member.id}`}>
                        {t("fa.off.transfer", { count: member.open_matters })}
                      </label>
                      <select
                        className="text-input"
                        id={`transfer-${member.id}`}
                        onChange={(event) => setTransferTo(event.target.value)}
                        value={transferTo}
                      >
                        <option value="">{t("fa.off.choose")}</option>
                        {active
                          .filter((other) => other.id !== member.id)
                          .map((other) => (
                            <option key={other.id} value={other.id}>
                              {other.name} — {other.role.name}
                            </option>
                          ))}
                      </select>
                    </>
                  )}
                  <span className="row-actions">
                    <button
                      className="small-button danger"
                      disabled={busy || (member.open_matters > 0 && !transferTo)}
                      onClick={() =>
                        void memberAction(
                          member,
                          "deactivate",
                          transferTo ? { transfer_to: transferTo } : {},
                          t("fa.members.deactivated", { name: member.name })
                        ).then((ok) => ok && setOffboarding(null))
                      }
                      type="button"
                    >
                      {t("fa.off.confirm")}
                    </button>
                    <button className="small-button" onClick={() => setOffboarding(null)} type="button">
                      {t("fa.cancel")}
                    </button>
                  </span>
                </div>
              )}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function AddMember({ roles, onDone }: { roles: AdminRole[]; onDone: (message: string) => void }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"link" | "password">("link");
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "", role_id: "" });
  const [password, setPassword] = useState("");
  const [created, setCreated] = useState<{ email: string; password: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const roleId = form.role_id || defaultRoleId(roles);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await apiRequest("/api/v1/organizations/admin/members/", {
        method: "POST",
        body: { ...form, role_id: roleId, temporary_password: mode === "password" ? password : "" },
      });
      if (mode === "password") setCreated({ email: form.email, password });
      onDone(
        mode === "password"
          ? t("fa.add.createdWithPassword", { email: form.email })
          : t("fa.add.createdWithLink", { email: form.email })
      );
      setForm({ first_name: "", last_name: "", email: "", role_id: form.role_id });
      setPassword("");
      if (mode === "link") setOpen(false);
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("fa.failed"));
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button className="new-button admin-add" onClick={() => setOpen(true)} type="button">
        <UserPlus size={15} aria-hidden="true" /> {t("fa.add.open")}
      </button>
    );
  }

  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>
          <UserPlus size={16} aria-hidden="true" /> {t("fa.add.title")}
        </h2>
      </div>
      {created ? (
        <div className="service-notice" role="status">
          <p>{t("fa.add.handOver", { email: created.email })}</p>
          <p className="temp-password">
            <code>{created.password}</code>{" "}
            <button className="small-button" onClick={() => void navigator.clipboard?.writeText(created.password)} type="button">
              <Copy size={13} aria-hidden="true" /> {t("fa.copy")}
            </button>
          </p>
          <p className="subtle small-note">{t("fa.add.handOverHint")}</p>
          <button className="small-button" onClick={() => { setCreated(null); setOpen(false); }} type="button">
            {t("fa.done")}
          </button>
        </div>
      ) : (
        <form className="admin-form" onSubmit={submit}>
          <div className="field-row">
            <span>
              <label className="field-label" htmlFor="add-first">{t("fa.add.first")}</label>
              <input className="text-input" id="add-first" onChange={(e) => setForm({ ...form, first_name: e.target.value })} required value={form.first_name} />
            </span>
            <span>
              <label className="field-label" htmlFor="add-last">{t("fa.add.last")}</label>
              <input className="text-input" id="add-last" onChange={(e) => setForm({ ...form, last_name: e.target.value })} value={form.last_name} />
            </span>
          </div>
          <label className="field-label" htmlFor="add-email">{t("fa.add.email")}</label>
          <input className="text-input" id="add-email" onChange={(e) => setForm({ ...form, email: e.target.value })} required type="email" value={form.email} />
          <label className="field-label" htmlFor="add-role">{t("fa.members.role")}</label>
          <select className="text-input" id="add-role" onChange={(e) => setForm({ ...form, role_id: e.target.value })} value={roleId}>
            {roles.map((role) => (
              <option key={role.id} value={role.id}>{role.name}</option>
            ))}
          </select>
          <fieldset className="access-mode">
            <legend className="field-label">{t("fa.add.access")}</legend>
            <label className="inline-check">
              <input checked={mode === "link"} name="access-mode" onChange={() => setMode("link")} type="radio" />
              <span>{t("fa.add.modeLink")}</span>
            </label>
            <label className="inline-check">
              <input
                checked={mode === "password"}
                name="access-mode"
                onChange={() => {
                  setMode("password");
                  if (!password) setPassword(generateTemporaryPassword());
                }}
                type="radio"
              />
              <span>{t("fa.add.modePassword")}</span>
            </label>
          </fieldset>
          {mode === "password" && (
            <>
              <label className="field-label" htmlFor="add-password">
                <KeyRound size={13} aria-hidden="true" /> {t("fa.add.tempPassword")}
              </label>
              <span className="row-actions">
                <input className="text-input temp-password-input" id="add-password" onChange={(e) => setPassword(e.target.value)} value={password} />
                <button className="small-button" onClick={() => setPassword(generateTemporaryPassword())} type="button">
                  <RefreshCw size={13} aria-hidden="true" /> {t("fa.add.generate")}
                </button>
              </span>
              <p className="subtle small-note">{t("fa.add.tempHint")}</p>
            </>
          )}
          {error && <p className="field-error">{error}</p>}
          <span className="row-actions">
            <button className="new-button" disabled={busy} type="submit">
              <UserPlus size={15} aria-hidden="true" /> {t("fa.add.submit")}
            </button>
            <button className="small-button" onClick={() => setOpen(false)} type="button">{t("fa.cancel")}</button>
          </span>
        </form>
      )}
    </section>
  );
}
