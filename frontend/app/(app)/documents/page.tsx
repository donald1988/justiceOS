"use client";

import { useForm } from "react-hook-form";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Download, FileStack, Plus, ShieldAlert } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { DocumentTemplate, Matter, MatterDocument } from "@/lib/types";

type UploadForm = {
  matter_id: string;
  title: string;
  file: FileList;
};

type TemplateForm = {
  title: string;
  category: string;
  description: string;
  body_text: string;
};

export default function DocumentsPage() {
  const queryClient = useQueryClient();
  const { t, tEnum } = useI18n();
  const [formError, setFormError] = useState<string | null>(null);
  const [templateFormError, setTemplateFormError] = useState<string | null>(null);
  const [applyError, setApplyError] = useState<string | null>(null);
  const [applyingTemplateId, setApplyingTemplateId] = useState<string | null>(null);
  const [applyMatterId, setApplyMatterId] = useState("");
  const documentsQuery = useQuery({
    queryKey: ["documents"],
    queryFn: () => apiRequest<MatterDocument[]>("/api/v1/documents/"),
  });
  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: () => apiRequest<Matter[]>("/api/v1/matters/"),
  });
  const templatesQuery = useQuery({
    queryKey: ["document-templates"],
    queryFn: () => apiRequest<DocumentTemplate[]>("/api/v1/documents/templates/"),
  });
  const {
    register,
    handleSubmit,
    reset,
    formState: { isSubmitting },
  } = useForm<UploadForm>();
  const {
    register: registerTemplate,
    handleSubmit: handleTemplateSubmit,
    reset: resetTemplateForm,
    formState: { isSubmitting: isSubmittingTemplate },
  } = useForm<TemplateForm>();

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    const file = values.file?.[0];
    if (!file) {
      setFormError(t("docs.chooseFile"));
      return;
    }
    const formData = new FormData();
    formData.append("matter_id", values.matter_id);
    formData.append("title", values.title);
    formData.append("file", file);
    try {
      await apiRequest("/api/v1/documents/upload/", { method: "POST", body: formData, isFormData: true });
      reset();
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
    } catch (error) {
      setFormError(
        error instanceof ApiError
          ? typeof error.detail === "object" && error.detail && "detail" in (error.detail as object)
            ? String((error.detail as { detail: string }).detail)
            : String(error.detail)
          : t("docs.uploadFailed")
      );
    }
  });

  const onCreateTemplate = handleTemplateSubmit(async (values) => {
    setTemplateFormError(null);
    try {
      await apiRequest("/api/v1/documents/templates/", { method: "POST", body: values });
      resetTemplateForm();
      await queryClient.invalidateQueries({ queryKey: ["document-templates"] });
    } catch (error) {
      setTemplateFormError(
        error instanceof ApiError ? formatApiErrorDetail(error.detail) : t("docs.saveFailed")
      );
    }
  });

  async function handleApplyTemplate(templateId: string) {
    setApplyError(null);
    if (!applyMatterId) {
      setApplyError(t("docs.chooseMatter"));
      return;
    }
    setApplyingTemplateId(templateId);
    try {
      await apiRequest(`/api/v1/documents/templates/${templateId}/apply/`, {
        method: "POST",
        body: { matter_id: applyMatterId },
      });
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
    } catch (error) {
      setApplyError(
        error instanceof ApiError ? formatApiErrorDetail(error.detail) : t("docs.applyFailed")
      );
    } finally {
      setApplyingTemplateId(null);
    }
  }

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("docs.eyebrow")}</p>
          <h1>{t("docs.title")}</h1>
        </div>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>{t("docs.all")}</h2>
          </div>
          <div className="matter-list">
            {documentsQuery.data?.length === 0 && <p className="empty-state">{t("docs.empty")}</p>}
            {documentsQuery.data?.map((document) => (
              <article className="matter-row" key={document.id}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{document.title}</strong>
                  <span>
                    {tEnum("docCategory", document.category)} <b>&middot;</b>{" "}
                    {tEnum("docClass", document.classification)}
                  </span>
                </div>
                <span className="due">
                  {document.latest_version?.processing_status === "REJECTED" && (
                    <ShieldAlert size={14} aria-hidden="true" />
                  )}
                  {tEnum("processing", document.latest_version?.processing_status ?? "PENDING")}
                  {document.latest_version?.processing_status === "AVAILABLE" && (
                    <a
                      className="small-button"
                      href={`/api/v1/documents/${document.id}/download/`}
                      title={t("ws.download")}
                    >
                      <Download size={14} aria-hidden="true" />
                    </a>
                  )}
                </span>
              </article>
            ))}
          </div>
        </section>

        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>{t("docs.upload")}</h2>
          </div>
          <form className="simple-form" onSubmit={onSubmit}>
            <label className="field-label" htmlFor="matter_id">
              {t("ws.matter")}
            </label>
            <select className="text-input" id="matter_id" {...register("matter_id", { required: true })}>
              <option value="">{t("docs.selectMatter")}</option>
              {mattersQuery.data?.map((matter) => (
                <option key={matter.id} value={matter.id}>
                  {matter.title}
                </option>
              ))}
            </select>

            <label className="field-label" htmlFor="title">
              {t("ws.title")}
            </label>
            <input className="text-input" id="title" {...register("title", { required: true })} />

            <label className="field-label" htmlFor="file">
              {t("docs.file")}
            </label>
            <input
              className="text-input"
              id="file"
              type="file"
              accept=".pdf,.doc,.docx,.odt,.rtf,.txt,.md,.csv,.xls,.xlsx,.ods,.ppt,.pptx,.odp,.eml,.msg,.png,.jpg,.jpeg,.gif,.webp,.tif,.tiff,.heic"
              aria-describedby="file-hint"
              {...register("file", { required: true })}
            />
            <p className="muted small-note" id="file-hint">
              {t("docs.fileHint")}
            </p>

            {formError && <p className="field-error">{formError}</p>}

            <button className="new-button auth-submit" disabled={isSubmitting} type="submit">
              <Plus size={16} aria-hidden="true" /> {t("docs.uploadButton")}
            </button>
          </form>
        </section>
      </section>

      <section className="dashboard-grid" style={{ marginTop: 24 }}>
        <section className="panel matters-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">{t("docs.templatesEyebrow")}</p>
              <h2>{t("docs.templates")}</h2>
            </div>
          </div>
          <div className="settings-body">
            <div className="inline-form">
              <select
                className="text-input"
                onChange={(event) => setApplyMatterId(event.target.value)}
                value={applyMatterId}
              >
                <option value="">{t("docs.applyTo")}</option>
                {mattersQuery.data?.map((matter) => (
                  <option key={matter.id} value={matter.id}>
                    {matter.title}
                  </option>
                ))}
              </select>
            </div>
            {applyError && <p className="field-error">{applyError}</p>}
          </div>
          <div className="matter-list">
            {templatesQuery.data?.length === 0 && (
              <p className="empty-state">{t("docs.noTemplates")}</p>
            )}
            {templatesQuery.data?.map((template) => (
              <article
                className="matter-row"
                key={template.id}
                style={{ gridTemplateColumns: "8px minmax(0,1fr) auto" }}
              >
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{template.title}</strong>
                  <span>
                    {tEnum("docCategory", template.category)}
                    {template.practice_area_name && (
                      <>
                        {" "}
                        <b>&middot;</b> {template.practice_area_name}
                      </>
                    )}
                  </span>
                </div>
                <button
                  className="small-button primary"
                  disabled={applyingTemplateId === template.id}
                  onClick={() => handleApplyTemplate(template.id)}
                  type="button"
                >
                  <FileStack size={14} aria-hidden="true" />{" "}
                  {applyingTemplateId === template.id ? t("docs.applying") : t("docs.useTemplate")}
                </button>
              </article>
            ))}
          </div>
        </section>

        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>{t("docs.newTemplate")}</h2>
          </div>
          <form className="simple-form" onSubmit={onCreateTemplate}>
            <label className="field-label" htmlFor="template-title">
              {t("ws.title")}
            </label>
            <input
              className="text-input"
              id="template-title"
              {...registerTemplate("title", { required: true })}
            />

            <label className="field-label" htmlFor="template-category">
              {t("docs.category")}
            </label>
            <select className="text-input" id="template-category" {...registerTemplate("category")}>
              {["OTHER", "PLEADINGS", "CONTRACTS", "CORRESPONDENCE", "DISCOVERY"].map((code) => (
                <option key={code} value={code}>
                  {tEnum("docCategory", code)}
                </option>
              ))}
            </select>

            <label className="field-label" htmlFor="template-description">
              {t("docs.description")}
            </label>
            <input className="text-input" id="template-description" {...registerTemplate("description")} />

            <label className="field-label" htmlFor="template-body">
              {t("docs.draft")}
            </label>
            <textarea
              className="text-input"
              id="template-body"
              rows={6}
              {...registerTemplate("body_text", { required: true })}
            />

            {templateFormError && <p className="field-error">{templateFormError}</p>}

            <button className="new-button auth-submit" disabled={isSubmittingTemplate} type="submit">
              <Plus size={16} aria-hidden="true" /> {t("docs.saveTemplate")}
            </button>
          </form>
        </section>
      </section>
    </>
  );
}
