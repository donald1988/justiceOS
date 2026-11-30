"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlarmClock } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { Deadline } from "@/lib/types";

const SOURCES: Deadline["source"][] = [
  "MANUAL",
  "COURT_ORDER",
  "DOCUMENT_EXTRACTED",
  "LEGAL_RULE_CALCULATED",
  "AI_SUGGESTED",
];

function minDateTimeLocal(): string {
  const now = new Date();
  now.setSeconds(0, 0);
  return now.toISOString().slice(0, 16);
}


export default function DeadlinesPanel({ matterId }: { matterId: string }) {
  const queryClient = useQueryClient();
  const { t, tEnum, language } = useI18n();
  const formatDate = (value: string) =>
    new Date(value).toLocaleDateString(language, { dateStyle: "medium" });
  const [title, setTitle] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [source, setSource] = useState<Deadline["source"]>("MANUAL");
  const [error, setError] = useState<string | null>(null);
  const [approvingId, setApprovingId] = useState<string | null>(null);

  const deadlinesQuery = useQuery({
    queryKey: ["deadlines", matterId],
    queryFn: () => apiRequest<Deadline[]>(`/api/v1/court-prep/matters/${matterId}/deadlines/`),
  });

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["deadlines", matterId] });
  }

  async function handleCreate(event: React.FormEvent) {
    event.preventDefault();
    if (!title.trim() || !dueAt) {
      setError(t("dl.required"));
      return;
    }
    setError(null);
    try {
      await apiRequest(`/api/v1/court-prep/matters/${matterId}/deadlines/`, {
        method: "POST",
        body: { title, due_at: new Date(dueAt).toISOString(), source },
      });
      setTitle("");
      setDueAt("");
      await refresh();
    } catch (submitError) {
      setError(submitError instanceof ApiError ? formatApiErrorDetail(submitError.detail) : t("dl.createFailed"));
    }
  }

  async function handleApprove(deadlineId: string) {
    setError(null);
    setApprovingId(deadlineId);
    try {
      await apiRequest(`/api/v1/court-prep/deadlines/${deadlineId}/approve/`, { method: "POST", body: {} });
      await refresh();
    } catch (submitError) {
      setError(submitError instanceof ApiError ? String(submitError.detail) : t("dl.confirmFailed"));
    } finally {
      setApprovingId(null);
    }
  }

  const deadlines = deadlinesQuery.data ?? [];

  return (
    <section className="panel calendar-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">{t("dl.eyebrow")}</p>
          <h2>{t("dl.title")}</h2>
        </div>
      </div>

      <div className="deadline-list">
        {deadlines.length === 0 && <p className="empty-state">{t("dl.empty")}</p>}
        {deadlines.map((deadline) => (
          <article className="deadline" key={deadline.id}>
            <div className="deadline-date">
              <b>{new Date(deadline.due_at).getDate()}</b>
              <small>{new Date(deadline.due_at).toLocaleDateString(language, { month: "short" })}</small>
            </div>
            <span>
              <strong>{deadline.title}</strong>
              <small>
                {formatDate(deadline.due_at)} <b>&middot;</b> {tEnum("deadlineSource", deadline.source)}
              </small>
              <span className={`status-pill ${deadline.is_confirmed ? "confirmed" : "unconfirmed"}`}>
                {deadline.is_confirmed ? t("dl.confirmed") : t("dl.needsConfirmation")}
              </span>
              {!deadline.is_confirmed && deadline.source === "AI_SUGGESTED" && (
                <button
                  className="small-button primary"
                  disabled={approvingId === deadline.id}
                  onClick={() => handleApprove(deadline.id)}
                  type="button"
                >
                  {t("dl.confirm")}
                </button>
              )}
            </span>
          </article>
        ))}
      </div>

      <form className="simple-form" onSubmit={handleCreate}>
        <label className="field-label" htmlFor="deadline-title">
          {t("dl.new")}
        </label>
        <input
          className="text-input"
          id="deadline-title"
          onChange={(event) => setTitle(event.target.value)}
          placeholder={t("dl.placeholder")}
          value={title}
        />

        <label className="field-label" htmlFor="deadline-due-at">
          {t("dl.due")}
        </label>
        <input
          className="text-input"
          id="deadline-due-at"
          min={minDateTimeLocal()}
          onChange={(event) => setDueAt(event.target.value)}
          type="datetime-local"
          value={dueAt}
        />

        <label className="field-label" htmlFor="deadline-source">
          {t("dl.source")}
        </label>
        <select
          className="text-input"
          id="deadline-source"
          onChange={(event) => setSource(event.target.value as Deadline["source"])}
          value={source}
        >
          {SOURCES.map((sourceOption) => (
            <option key={sourceOption} value={sourceOption}>
              {tEnum("deadlineSource", sourceOption)}
            </option>
          ))}
        </select>

        {error && <p className="field-error">{error}</p>}

        <button className="new-button auth-submit" type="submit">
          <AlarmClock size={16} aria-hidden="true" /> {t("dl.addButton")}
        </button>
      </form>
    </section>
  );
}
