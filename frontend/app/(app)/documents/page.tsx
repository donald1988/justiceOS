"use client";

import { useForm } from "react-hook-form";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Download, Plus, ShieldAlert } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import type { Matter, MatterDocument } from "@/lib/types";

type UploadForm = {
  matter_id: string;
  title: string;
  file: FileList;
};

export default function DocumentsPage() {
  const queryClient = useQueryClient();
  const [formError, setFormError] = useState<string | null>(null);
  const documentsQuery = useQuery({
    queryKey: ["documents"],
    queryFn: () => apiRequest<MatterDocument[]>("/api/v1/documents/"),
  });
  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: () => apiRequest<Matter[]>("/api/v1/matters/"),
  });
  const {
    register,
    handleSubmit,
    reset,
    formState: { isSubmitting },
  } = useForm<UploadForm>();

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    const file = values.file?.[0];
    if (!file) {
      setFormError("Choose a file to upload.");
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
          : "Upload failed."
      );
    }
  });

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">Case documents</p>
          <h1>Documents</h1>
        </div>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>All documents</h2>
          </div>
          <div className="matter-list">
            {documentsQuery.data?.length === 0 && <p className="empty-state">No documents yet.</p>}
            {documentsQuery.data?.map((document) => (
              <article className="matter-row" key={document.id}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{document.title}</strong>
                  <span>
                    {document.category} <b>&middot;</b> {document.classification}
                  </span>
                </div>
                <span className="due">
                  {document.latest_version?.processing_status === "REJECTED" && (
                    <ShieldAlert size={14} aria-hidden="true" />
                  )}
                  {document.latest_version?.processing_status ?? "PENDING"}
                  {document.latest_version?.processing_status === "AVAILABLE" && (
                    <a
                      className="small-button"
                      href={`/api/v1/documents/${document.id}/download/`}
                      title="Download"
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
            <h2>Upload document</h2>
          </div>
          <form className="simple-form" onSubmit={onSubmit}>
            <label className="field-label" htmlFor="matter_id">
              Matter
            </label>
            <select className="text-input" id="matter_id" {...register("matter_id", { required: true })}>
              <option value="">Select a matter</option>
              {mattersQuery.data?.map((matter) => (
                <option key={matter.id} value={matter.id}>
                  {matter.title}
                </option>
              ))}
            </select>

            <label className="field-label" htmlFor="title">
              Title
            </label>
            <input className="text-input" id="title" {...register("title", { required: true })} />

            <label className="field-label" htmlFor="file">
              File
            </label>
            <input className="text-input" id="file" type="file" {...register("file", { required: true })} />

            {formError && <p className="field-error">{formError}</p>}

            <button className="new-button auth-submit" disabled={isSubmitting} type="submit">
              <Plus size={16} aria-hidden="true" /> Upload
            </button>
          </form>
        </section>
      </section>
    </>
  );
}
