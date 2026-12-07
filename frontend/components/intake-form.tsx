"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { usePracticeAreas } from "@/lib/reference";
import { useSearchContext } from "@/lib/search-context";
import type { InquiryUrgency, Jurisdiction } from "@/lib/types";

type Answer = string | boolean | number;
type Question = {
  id: string;
  type: "text" | "textarea" | "select" | "boolean" | "date" | "number";
  required: boolean;
  label: string;
  help: string;
  options?: { value: string; label: string }[];
  show_if?: { question: string; equals: Answer };
};

type Draft = {
  name: string;
  phone: string;
  practiceArea: string;
  message: string;
  urgency: InquiryUrgency;
  knownDeadline: string;
  otherParties: string;
  matterJurisdiction: string;
  answers: Record<string, Answer>;
};

const URGENCY_OPTIONS = ["ROUTINE", "SOON", "URGENT"] as const satisfies readonly InquiryUrgency[];

function draftKey(professionalId: string) {
  return `justiceos.intake-draft.${professionalId}`;
}

// Drafts are a per-browser convenience only (never required, never sent until submitted).
function readDraft(professionalId: string): Partial<Draft> {
  try {
    const raw = window.localStorage.getItem(draftKey(professionalId));
    return raw ? (JSON.parse(raw) as Partial<Draft>) : {};
  } catch {
    return {};
  }
}

/** Pre-fills the consultation request for a professional (e.g. from the matching page), so a
 * visitor who signs in on the way finds their answers already there. */
export function saveIntakeDraft(professionalId: string, draft: Partial<Draft>) {
  try {
    window.localStorage.setItem(draftKey(professionalId), JSON.stringify({ ...readDraft(professionalId), ...draft }));
  } catch {
    // Storage unavailable: the person simply types their message again.
  }
}

function writeDraft(professionalId: string, draft: Draft | null) {
  try {
    if (draft) window.localStorage.setItem(draftKey(professionalId), JSON.stringify(draft));
    else window.localStorage.removeItem(draftKey(professionalId));
  } catch {
    // Storage unavailable (private mode, blocked): the form still works without drafts.
  }
}

/**
 * Guided intake sent to one professional. Captures the practice area, urgency, any deadline and
 * the other people involved (used by the firm's conflict check), behind a required notice.
 */
export default function IntakeForm({
  professionalId,
  country,
  defaultName,
  defaultPracticeArea,
  onSent,
}: {
  professionalId: string;
  /** The professional's country: areas are listed as offered and named there. */
  country: string;
  defaultName: string;
  defaultPracticeArea: string;
  onSent: () => void;
}) {
  const { t } = useI18n();
  const practiceAreasQuery = usePracticeAreas(country);
  const { context } = useSearchContext();
  const jurisdictionsQuery = useQuery({
    queryKey: ["public-jurisdictions", country],
    queryFn: () => apiRequest<Jurisdiction[]>(`/api/v1/jurisdictions/?country=${country}`),
    enabled: Boolean(country),
  });
  const jurisdictions = (jurisdictionsQuery.data ?? []).filter((j) => j.level !== "SUPRANATIONAL");
  const [draft, setDraft] = useState<Draft>(() => ({
    name: defaultName,
    phone: "",
    practiceArea: defaultPracticeArea,
    message: "",
    urgency: "",
    knownDeadline: "",
    otherParties: "",
    // Reuse what the client already chose on the matching page instead of asking again.
    matterJurisdiction: context.matterJurisdiction,
    answers: {},
    ...(typeof window === "undefined" ? {} : readDraft(professionalId)),
  }));
  const templateQuery = useQuery({
    queryKey: ["intake-template", country, draft.practiceArea],
    queryFn: () =>
      apiRequest<{ questions: Question[] }>(
        `/api/v1/professionals/intake-template/?${new URLSearchParams({ country, practice_area: draft.practiceArea })}`
      ),
    enabled: Boolean(country),
  });
  const questions = templateQuery.data?.questions ?? [];
  const visible = (question: Question) =>
    !question.show_if || draft.answers[question.show_if.question] === question.show_if.equals;
  // A single national jurisdiction (e.g. Cameroon) needs no choice.
  const matterCode = jurisdictions.some((j) => j.code === draft.matterJurisdiction)
    ? draft.matterJurisdiction
    : jurisdictions.length === 1
      ? jurisdictions[0].code
      : "";
  const [acknowledged, setAcknowledged] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isSending, setIsSending] = useState(false);
  const sent = useRef(false);

  useEffect(() => {
    if (!sent.current) writeDraft(professionalId, draft);
  }, [draft, professionalId]);

  function update<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  function answer(questionId: string, value: Answer | "") {
    setDraft((current) => {
      const answers = { ...current.answers };
      if (value === "") delete answers[questionId];
      else answers[questionId] = value;
      return { ...current, answers };
    });
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setIsSending(true);
    try {
      await apiRequest(`/api/v1/professionals/directory/${professionalId}/inquiries/`, {
        method: "POST",
        body: {
          name: draft.name,
          phone: draft.phone,
          message: draft.message,
          practice_area: draft.practiceArea || null,
          urgency: draft.urgency,
          known_deadline: draft.knownDeadline || null,
          other_parties: draft.otherParties
            .split("\n")
            .map((line) => line.trim())
            .filter(Boolean)
            .slice(0, 10),
          notice_acknowledged: acknowledged,
          matter_jurisdiction: matterCode || null,
          // Only answers to questions currently shown are sent.
          answers: Object.fromEntries(
            questions.filter(visible).filter((q) => q.id in draft.answers).map((q) => [q.id, draft.answers[q.id]])
          ),
        },
      });
      sent.current = true;
      writeDraft(professionalId, null);
      onSent();
    } catch (submitError) {
      setError(
        submitError instanceof ApiError
          ? formatApiErrorDetail(submitError.detail)
          : t("intake.failed")
      );
    } finally {
      setIsSending(false);
    }
  }

  const id = (field: string) => `intake-${professionalId}-${field}`;

  return (
    <form className="simple-form intake-form" onSubmit={handleSubmit}>
      <label className="field-label" htmlFor={id("area")}>
        {t("intake.area")}
      </label>
      <select
        className="text-input"
        id={id("area")}
        onChange={(event) => update("practiceArea", event.target.value)}
        value={draft.practiceArea}
      >
        <option value="">{t("intake.areaUnsure")}</option>
        {practiceAreasQuery.data?.map((area) => (
          <option key={area.id} value={area.code}>
            {area.display_name}
          </option>
        ))}
      </select>

      {jurisdictions.length > 1 && (
        <>
          <label className="field-label" htmlFor={id("matter")}>
            {t("match.matterJurisdiction")} <small>({t("common.optional")})</small>
          </label>
          <select
            className="text-input"
            id={id("matter")}
            onChange={(event) => update("matterJurisdiction", event.target.value)}
            value={matterCode}
          >
            <option value="">{t("match.chooseJurisdiction")}</option>
            {jurisdictions.map((jurisdiction) => (
              <option key={jurisdiction.id} value={jurisdiction.code}>
                {jurisdiction.display_name}
              </option>
            ))}
          </select>
        </>
      )}

      {questions.filter(visible).map((question) => (
        <div className="intake-question" key={question.id}>
          {question.type === "boolean" ? (
            <fieldset className="intake-urgency">
              <legend className="field-label">
                {question.label} {!question.required && <small>({t("common.optional")})</small>}
              </legend>
              {[true, false].map((value) => (
                <label className="inline-check" key={String(value)}>
                  <input
                    checked={draft.answers[question.id] === value}
                    name={id(question.id)}
                    onChange={() => answer(question.id, value)}
                    required={question.required}
                    type="radio"
                  />
                  {value ? t("intake.yes") : t("intake.no")}
                </label>
              ))}
            </fieldset>
          ) : (
            <>
              <label className="field-label" htmlFor={id(question.id)}>
                {question.label} {!question.required && <small>({t("common.optional")})</small>}
              </label>
              {question.type === "select" ? (
                <select
                  className="text-input"
                  id={id(question.id)}
                  onChange={(event) => answer(question.id, event.target.value)}
                  required={question.required}
                  value={String(draft.answers[question.id] ?? "")}
                >
                  <option value="">{t("intake.chooseOne")}</option>
                  {question.options?.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              ) : question.type === "textarea" ? (
                <textarea
                  className="text-input"
                  id={id(question.id)}
                  maxLength={2000}
                  onChange={(event) => answer(question.id, event.target.value)}
                  required={question.required}
                  rows={3}
                  value={String(draft.answers[question.id] ?? "")}
                />
              ) : (
                <input
                  className="text-input"
                  id={id(question.id)}
                  maxLength={500}
                  onChange={(event) =>
                    answer(
                      question.id,
                      question.type === "number" && event.target.value !== ""
                        ? Number(event.target.value)
                        : event.target.value
                    )
                  }
                  required={question.required}
                  type={question.type === "date" ? "date" : question.type === "number" ? "number" : "text"}
                  value={String(draft.answers[question.id] ?? "")}
                />
              )}
            </>
          )}
          {question.help && <p className="subtle small-note">{question.help}</p>}
        </div>
      ))}

      <label className="field-label" htmlFor={id("message")}>
        {t("intake.message")}
      </label>
      <textarea
        className="text-input"
        id={id("message")}
        maxLength={4000}
        onChange={(event) => update("message", event.target.value)}
        placeholder={t("intake.messagePlaceholder")}
        required
        rows={4}
        value={draft.message}
      />

      <fieldset className="intake-urgency">
        <legend className="field-label">{t("intake.urgency")}</legend>
        {URGENCY_OPTIONS.map((option) => (
          <label className="inline-check" key={option}>
            <input
              checked={draft.urgency === option}
              name={id("urgency")}
              onChange={() => update("urgency", option)}
              type="radio"
            />
            {t(`intake.urgency.${option}`)}
          </label>
        ))}
      </fieldset>

      <label className="field-label" htmlFor={id("deadline")}>
        {t("intake.deadline")} <small>({t("common.optional")})</small>
      </label>
      <input
        className="text-input"
        id={id("deadline")}
        onChange={(event) => update("knownDeadline", event.target.value)}
        type="date"
        value={draft.knownDeadline}
      />

      <label className="field-label" htmlFor={id("parties")}>
        {t("intake.parties")} <small>({t("intake.partiesOptional")})</small>
      </label>
      <textarea
        aria-describedby={id("parties-hint")}
        className="text-input"
        id={id("parties")}
        onChange={(event) => update("otherParties", event.target.value)}
        placeholder={t("intake.partiesPlaceholder")}
        rows={2}
        value={draft.otherParties}
      />
      <p className="subtle small-note" id={id("parties-hint")}>
        {t("intake.partiesHint")}
      </p>

      <div className="field-row">
        <input
          aria-label={t("intake.name")}
          className="text-input"
          onChange={(event) => update("name", event.target.value)}
          placeholder={t("intake.name")}
          required
          value={draft.name}
        />
        <input
          aria-label={t("intake.phone")}
          className="text-input"
          onChange={(event) => update("phone", event.target.value)}
          placeholder={t("intake.phone")}
          type="tel"
          value={draft.phone}
        />
      </div>

      <label className="intake-notice">
        <input
          checked={acknowledged}
          onChange={(event) => setAcknowledged(event.target.checked)}
          required
          type="checkbox"
        />
        <span>
          <ShieldAlert size={14} aria-hidden="true" /> {t("intake.notice")}
        </span>
      </label>

      {error && <p className="field-error">{error}</p>}
      <button className="small-button primary" disabled={isSending || !acknowledged} type="submit">
        {isSending ? t("intake.sending") : t("intake.send")}
      </button>
      <p className="subtle small-note">{t("intake.draftNote")}</p>
    </form>
  );
}
