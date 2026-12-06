"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Lock, Plus, Save, Trash2 } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import type { AdminOverview, AdminRole, PermissionGroup, RolePreset } from "@/lib/firm-admin";
import { useI18n, type MessageKey } from "@/lib/i18n";

type Draft = { id: string | null; name: string; description: string; permissions: string[] };

export default function RolesTab({
  overview,
  roles,
  catalog,
  presets,
}: {
  overview: AdminOverview;
  roles: AdminRole[];
  catalog: PermissionGroup[];
  presets: RolePreset[];
}) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const canEdit = overview.capabilities.assign_roles;
  const mine = new Set(overview.my_permissions);
  const selected = roles.find((role) => role.id === draft?.id) ?? null;
  const locked = selected?.is_owner ?? false;

  const describe = (code: string, fallback: string) => {
    const key = `fa.perm.${code}` as MessageKey;
    const text = t(key);
    return text === key ? fallback : text;
  };

  async function run(action: () => Promise<AdminRole | void>, message: string) {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const role = await action();
      await queryClient.invalidateQueries({ queryKey: ["admin-roles"] });
      if (role) setDraft({ id: role.id, name: role.name, description: role.description, permissions: role.permissions });
      setNotice(message);
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("fa.failed"));
    } finally {
      setBusy(false);
    }
  }

  const save = () =>
    draft &&
    run(
      () =>
        apiRequest<AdminRole>(
          draft.id ? `/api/v1/organizations/admin/roles/${draft.id}/` : "/api/v1/organizations/admin/roles/",
          { method: draft.id ? "PUT" : "POST", body: draft }
        ),
      t("fa.roles.saved")
    );

  const remove = () => {
    if (!draft?.id || !window.confirm(t("fa.roles.deleteConfirm", { name: draft.name }))) return;
    void run(async () => {
      await apiRequest(`/api/v1/organizations/admin/roles/${draft.id}/`, { method: "DELETE" });
      setDraft(null);
    }, t("fa.roles.deleted"));
  };

  const toggle = (code: string) =>
    draft &&
    setDraft({
      ...draft,
      permissions: draft.permissions.includes(code)
        ? draft.permissions.filter((item) => item !== code)
        : [...draft.permissions, code],
    });

  return (
    <div className="admin-tab roles-layout">
      <section className="panel">
        <div className="panel-heading">
          <h2>{t("fa.roles.title")}</h2>
        </div>
        <div className="matter-list">
          {roles.map((role) => (
            <button
              className={`matter-row template-row${role.id === draft?.id ? " selected" : ""}`}
              key={role.id}
              onClick={() =>
                setDraft({ id: role.id, name: role.name, description: role.description, permissions: role.permissions })
              }
              type="button"
            >
              <div className="matter-info">
                <strong>
                  {role.name} {role.is_owner && <Lock size={12} aria-label={t("fa.roles.locked")} />}
                </strong>
                <span>
                  {t("fa.roles.summary", { members: role.members, permissions: role.permissions.length })}
                </span>
              </div>
            </button>
          ))}
        </div>
        {canEdit && (
          <>
            <p className="field-label">{t("fa.roles.fromPreset")}</p>
            <div className="preset-chips">
              {presets.map((preset) => (
                <button
                  className="small-button"
                  key={preset.key}
                  onClick={() =>
                    setDraft({
                      id: null,
                      name: preset.name,
                      description: preset.description,
                      permissions: preset.permissions,
                    })
                  }
                  type="button"
                >
                  <Plus size={12} aria-hidden="true" /> {preset.name}
                </button>
              ))}
              <button
                className="small-button"
                onClick={() => setDraft({ id: null, name: "", description: "", permissions: [] })}
                type="button"
              >
                <Plus size={12} aria-hidden="true" /> {t("fa.roles.blank")}
              </button>
            </div>
          </>
        )}
      </section>

      <section className="panel contract-editor">
        {!draft ? (
          <p className="empty-state">{t("fa.roles.pick")}</p>
        ) : (
          <>
            <label className="field-label" htmlFor="role-name">{t("fa.roles.name")}</label>
            <input
              className="text-input"
              disabled={!canEdit || locked}
              id="role-name"
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              value={draft.name}
            />
            <label className="field-label" htmlFor="role-description">{t("fa.roles.description")}</label>
            <input
              className="text-input"
              disabled={!canEdit || locked}
              id="role-description"
              onChange={(e) => setDraft({ ...draft, description: e.target.value })}
              value={draft.description}
            />
            {locked && <p className="service-notice">{t("fa.roles.ownerNotice")}</p>}
            {catalog.map((group) => (
              <fieldset className="permission-group" key={group.key}>
                <legend>{t(`fa.group.${group.key}` as MessageKey)}</legend>
                {group.permissions.map((permission) => {
                  const beyondMe = !overview.is_owner && !mine.has(permission.code);
                  return (
                    <label className="inline-check permission-check" key={permission.code}>
                      <input
                        checked={locked || draft.permissions.includes(permission.code)}
                        disabled={!canEdit || locked || beyondMe}
                        onChange={() => toggle(permission.code)}
                        type="checkbox"
                      />
                      <span>
                        {describe(permission.code, permission.description)}
                        {beyondMe && <small className="subtle"> — {t("fa.roles.notYours")}</small>}
                      </span>
                    </label>
                  );
                })}
              </fieldset>
            ))}
            {canEdit && !locked && (
              <span className="row-actions">
                <button className="new-button" disabled={busy || !draft.name.trim()} onClick={() => void save()} type="button">
                  <Save size={15} aria-hidden="true" /> {draft.id ? t("fa.roles.save") : t("fa.roles.create")}
                </button>
                {draft.id && !selected?.is_system && (
                  <button className="small-button" disabled={busy} onClick={remove} type="button">
                    <Trash2 size={13} aria-hidden="true" /> {t("fa.roles.delete")}
                  </button>
                )}
              </span>
            )}
          </>
        )}
        {notice && <p className="service-notice" role="status">{notice}</p>}
        {error && <p className="field-error">{error}</p>}
      </section>
    </div>
  );
}
