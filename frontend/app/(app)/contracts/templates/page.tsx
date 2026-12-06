"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Copy, FilePlus2, Save, Trash2 } from "lucide-react";

import { SectionsEditor, VariablesEditor } from "@/components/contract-editors";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { newSectionId, type ContractTemplate } from "@/lib/contracts";
import { useI18n } from "@/lib/i18n";

type Draft = Pick<ContractTemplate, "name" | "description" | "language" | "sections" | "variables">;

const BUILTINS = ["client_name", "client_email", "firm_name", "lawyer_name", "matter_title", "today"];

export default function ContractTemplatesPage() {
  const { t, language } = useI18n();
  const queryClient = useQueryClient();
  const templatesQuery = useQuery({
    queryKey: ["contract-templates"],
    queryFn: () => apiRequest<ContractTemplate[]>("/api/v1/contracts/templates/"),
  });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const templates = templatesQuery.data ?? [];
  const selected = templates.find((template) => template.id === selectedId) ?? null;

  function open(template: ContractTemplate) {
    setSelectedId(template.id);
    setDraft({
      name: template.name,
      description: template.description,
      language: template.language,
      sections: template.sections,
      variables: template.variables,
    });
    setError(null);
    setNotice(null);
  }

  async function run(action: () => Promise<ContractTemplate | void>, message?: string) {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const template = await action();
      await queryClient.invalidateQueries({ queryKey: ["contract-templates"] });
      if (template) open(template);
      if (message) setNotice(message);
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("ct.failed"));
    } finally {
      setBusy(false);
    }
  }

  const copy = (template: ContractTemplate) =>
    run(
      () => apiRequest<ContractTemplate>(`/api/v1/contracts/templates/${template.id}/copy/`, { method: "POST" }),
      t("ct.tpl.copied")
    );

  const createBlank = () =>
    run(() =>
      apiRequest<ContractTemplate>("/api/v1/contracts/templates/", {
        method: "POST",
        body: {
          name: t("ct.tpl.untitled"),
          language,
          sections: [{ id: newSectionId(), heading: t("ct.tpl.firstHeading"), body: "{{client_name}}" }],
          variables: [],
        },
      })
    );

  const save = () =>
    selected && draft
      ? run(
          () =>
            apiRequest<ContractTemplate>(`/api/v1/contracts/templates/${selected.id}/`, {
              method: "PUT",
              body: draft,
            }),
          t("ct.tpl.saved")
        )
      : undefined;

  const remove = () => {
    if (!selected || !window.confirm(t("ct.tpl.deleteConfirm", { name: selected.name }))) return;
    void run(async () => {
      await apiRequest(`/api/v1/contracts/templates/${selected.id}/`, { method: "DELETE" });
      setSelectedId(null);
      setDraft(null);
    });
  };

  const editable = selected && !selected.is_starter && draft;
  const fields = [
    ...BUILTINS.map((key) => ({ key, label: key })),
    ...(draft?.variables ?? []).filter((v) => v.key).map((v) => ({ key: v.key, label: v.label || v.key })),
  ];

  return (
    <>
      <section className="welcome-row">
        <div>
          <Link className="secondary-link" href="/contracts">
            <ArrowLeft size={14} aria-hidden="true" /> {t("ct.back")}
          </Link>
          <h1>{t("ct.templates")}</h1>
          <p className="subtle">{t("ct.tpl.lead")}</p>
        </div>
        <button className="small-button" disabled={busy} onClick={() => void createBlank()} type="button">
          <FilePlus2 size={14} aria-hidden="true" /> {t("ct.tpl.new")}
        </button>
      </section>

      <section className="contract-workspace">
        <div className="panel">
          <div className="matter-list">
            {templates.map((template) => (
              <button
                className={`matter-row template-row${template.id === selectedId ? " selected" : ""}`}
                key={template.id}
                onClick={() => open(template)}
                type="button"
              >
                <div className="matter-info">
                  <strong>{template.name}</strong>
                  <span>
                    {template.language.toUpperCase()} · {template.is_starter ? t("ct.tpl.starter") : t("ct.tpl.yours")}
                  </span>
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="panel contract-editor">
          {!selected && <p className="empty-state">{t("ct.tpl.pick")}</p>}
          {selected && selected.is_starter && (
            <>
              <h2>{selected.name}</h2>
              <p className="subtle">{selected.description}</p>
              <p className="service-notice">{t("ct.tpl.starterNotice")}</p>
              <button className="new-button" disabled={busy} onClick={() => void copy(selected)} type="button">
                <Copy size={15} aria-hidden="true" /> {t("ct.tpl.copy")}
              </button>
              <ol className="template-outline">
                {selected.sections.map((section) => (
                  <li key={section.id}>{section.heading}</li>
                ))}
              </ol>
            </>
          )}
          {editable && (
            <>
              <label className="field-label" htmlFor="tpl-name">
                {t("ct.tpl.name")}
              </label>
              <input className="text-input" id="tpl-name" onChange={(e) => setDraft({ ...draft, name: e.target.value })} value={draft.name} />
              <label className="field-label" htmlFor="tpl-description">
                {t("ct.tpl.description")}
              </label>
              <input
                className="text-input"
                id="tpl-description"
                onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                value={draft.description}
              />
              <label className="field-label" htmlFor="tpl-language">
                {t("ct.tpl.language")}
              </label>
              <select
                className="text-input"
                id="tpl-language"
                onChange={(e) => setDraft({ ...draft, language: e.target.value as Draft["language"] })}
                value={draft.language}
              >
                <option value="en">English</option>
                <option value="fr">Français</option>
                <option value="es">Español</option>
              </select>
              <h2>{t("ct.tpl.fields")}</h2>
              <p className="subtle small-note">{t("ct.tpl.fieldsHint")}</p>
              <VariablesEditor onChange={(variables) => setDraft({ ...draft, variables })} variables={draft.variables} />
              <h2>{t("ct.content")}</h2>
              <SectionsEditor fields={fields} onChange={(sections) => setDraft({ ...draft, sections })} sections={draft.sections} />
              <div className="contract-editor-actions">
                <button className="new-button" disabled={busy} onClick={() => void save()} type="button">
                  <Save size={15} aria-hidden="true" /> {t("ct.tpl.save")}
                </button>
                <button className="small-button" disabled={busy} onClick={remove} type="button">
                  <Trash2 size={14} aria-hidden="true" /> {t("ct.tpl.delete")}
                </button>
              </div>
            </>
          )}
          {notice && <p className="service-notice" role="status">{notice}</p>}
          {error && <p className="field-error">{error}</p>}
        </div>
      </section>
    </>
  );
}
