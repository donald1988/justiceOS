"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, ShieldOff } from "lucide-react";

import StaffShell from "@/components/staff-shell";
import { apiRequest, ApiError, ensureCsrfCookie, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { dateTime } from "@/lib/insights";
import { useSession } from "@/lib/session";
import type { PlatformRole } from "@/lib/types";

const ROLES: PlatformRole[] = ["superuser", "verification_reviewer", "platform_auditor"];
const API = "/api/v1/staff/team/";

type Member = {
  id: string;
  email: string;
  name: string;
  roles: PlatformRole[];
  has_mfa: boolean;
  last_login: string | null;
  created_at: string;
};

/** Platform administrators only: who is on the JusticeOS team and what each person may do.
 * Nobody can change their own roles, and the platform always keeps one administrator. */
export default function StaffTeamPage() {
  return (
    <StaffShell role="superuser">
      <Team />
    </StaffShell>
  );
}

/** Superuser includes every other role, so the stored list is reduced to what was chosen. */
function chosenRoles(roles: PlatformRole[]): PlatformRole[] {
  return roles.includes("superuser") ? ["superuser"] : roles;
}

function useTeamAction() {
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(path: string, method: "POST" | "PATCH" | "DELETE", body?: unknown) {
    setError(null);
    setBusy(true);
    try {
      await ensureCsrfCookie();
      const data = await apiRequest<{ team: Member[] }>(path, { method, body });
      queryClient.setQueryData(["staff-team"], data);
      return true;
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("in.failed"));
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { run, error, busy };
}

function RolePicker({ value, onChange }: { value: PlatformRole[]; onChange: (roles: PlatformRole[]) => void }) {
  const { t } = useI18n();
  const isAdmin = value.includes("superuser");
  return (
    <div className="team-roles">
      {ROLES.map((role) => (
        <label className="vf-check" key={role}>
          <input
            checked={value.includes(role)}
            disabled={role !== "superuser" && isAdmin}
            onChange={(event) =>
              onChange(event.target.checked ? [...value, role] : value.filter((item) => item !== role))
            }
            type="checkbox"
          />
          <span>
            <strong>{t(`staff.role.${role}` as MessageKey)}</strong>
            <small>{t(`staff.roleHelp.${role}` as MessageKey)}</small>
          </span>
        </label>
      ))}
    </div>
  );
}

function Team() {
  const { t, language } = useI18n();
  const me = useSession().data?.user;
  const team = useQuery({ queryKey: ["staff-team"], queryFn: () => apiRequest<{ team: Member[] }>(API) });
  const action = useTeamAction();
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState<PlatformRole[]>([]);
  const [form, setForm] = useState({ email: "", first_name: "", last_name: "" });
  const [newRoles, setNewRoles] = useState<PlatformRole[]>(["verification_reviewer"]);
  const [added, setAdded] = useState<string | null>(null);

  if (team.isError) return <p className="empty-state">{t("in.failed")}</p>;
  if (!team.data) return <p className="empty-state">{t("in.loading")}</p>;

  async function add(event: React.FormEvent) {
    event.preventDefault();
    setAdded(null);
    if (await action.run(API, "POST", { ...form, roles: chosenRoles(newRoles) })) {
      setAdded(form.email);
      setForm({ email: "", first_name: "", last_name: "" });
    }
  }

  return (
    <>
      <div className="welcome-row">
        <div>
          <p className="eyebrow">{t("staff.team.eyebrow")}</p>
          <h1>{t("staff.team.title")}</h1>
          <p className="subtle">{t("staff.team.lead")}</p>
        </div>
      </div>
      {action.error && (
        <p className="field-error" role="alert">
          {action.error}
        </p>
      )}

      <section className="panel in-section">
        <h3>{t("staff.team.members", { n: team.data.team.length })}</h3>
        <ul className="team-list">
          {team.data.team.map((member) => {
            const isMe = member.id === me?.id;
            return (
              <li key={member.id}>
                <div className="team-person">
                  <strong>
                    {member.name}
                    {isMe && <span className="subtle"> · {t("staff.team.you")}</span>}
                  </strong>
                  <small>{member.email}</small>
                  <small>
                    {member.has_mfa ? (
                      <span className="in-ok">
                        <ShieldCheck aria-hidden="true" size={13} /> {t("staff.team.mfaOn")}
                      </span>
                    ) : (
                      <span className="in-bad">
                        <ShieldOff aria-hidden="true" size={13} /> {t("staff.team.mfaOff")}
                      </span>
                    )}{" "}
                    · {t("staff.team.lastLogin", { when: dateTime(member.last_login, language) })}
                  </small>
                </div>
                {editing === member.id ? (
                  <div className="team-edit">
                    <RolePicker onChange={setDraft} value={draft} />
                    <div className="team-actions">
                      <button
                        className="vf-primary"
                        disabled={action.busy || draft.length === 0}
                        onClick={async () => {
                          if (await action.run(`${API}${member.id}/`, "PATCH", { roles: chosenRoles(draft) })) setEditing(null);
                        }}
                        type="button"
                      >
                        {t("staff.team.save")}
                      </button>
                      <button className="vf-secondary" onClick={() => setEditing(null)} type="button">
                        {t("staff.team.cancel")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="team-side">
                    <div className="team-badges">
                      {chosenRoles(member.roles).map((role) => (
                        <span className={`badge ${role === "superuser" ? "danger" : "ok"}`} key={role}>
                          {t(`staff.role.${role}` as MessageKey)}
                        </span>
                      ))}
                    </div>
                    {!isMe && (
                      <div className="team-actions">
                        <button
                          className="vf-secondary"
                          onClick={() => {
                            setDraft(chosenRoles(member.roles));
                            setEditing(member.id);
                          }}
                          type="button"
                        >
                          {t("staff.team.change")}
                        </button>
                        <button
                          className="vf-danger"
                          disabled={action.busy}
                          onClick={() => {
                            if (window.confirm(t("staff.team.confirmRemove", { name: member.name })))
                              void action.run(`${API}${member.id}/`, "DELETE");
                          }}
                          type="button"
                        >
                          {t("staff.team.remove")}
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </section>

      <section className="panel in-section">
        <h3>{t("staff.team.addTitle")}</h3>
        <p className="subtle">{t("staff.team.addLead")}</p>
        <form className="team-form" onSubmit={add}>
          <label>
            {t("staff.team.email")}
            <input
              onChange={(event) => setForm({ ...form, email: event.target.value })}
              required
              type="email"
              value={form.email}
            />
          </label>
          <label>
            {t("staff.team.firstName")}
            <input onChange={(event) => setForm({ ...form, first_name: event.target.value })} value={form.first_name} />
          </label>
          <label>
            {t("staff.team.lastName")}
            <input onChange={(event) => setForm({ ...form, last_name: event.target.value })} value={form.last_name} />
          </label>
          <RolePicker onChange={setNewRoles} value={newRoles} />
          <button className="vf-primary" disabled={action.busy || newRoles.length === 0} type="submit">
            {t("staff.team.add")}
          </button>
          {added && <p className="in-ok">{t("staff.team.added", { email: added })}</p>}
        </form>
      </section>
    </>
  );
}
