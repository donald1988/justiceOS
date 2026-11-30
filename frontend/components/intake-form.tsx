"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { InquiryUrgency, PracticeArea } from "@/lib/types";

type Draft = {
  name: string;
  phone: string;
  practiceArea: string;
  message: string;
  urgency: InquiryUrgency;
  knownDeadline: string;
  otherParties: string;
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
  defaultName,
  defaultPracticeArea,
  onSent,
}: {
  professionalId: string;
  defaultName: string;
  defaultPracticeArea: string;
  onSent: () => void;
}) {
  const { t } = useI18n();
  const practiceAreasQuery = useQuery({
    queryKey: ["public-practice-areas"],
    queryFn: () => apiRequest<PracticeArea[]>("/api/v1/professionals/practice-areas/"),
  });
  const [draft, setDraft] = useState<Draft>(() => ({
    name: defaultName,
    phone: "",
    practiceArea: defaultPracticeArea,
    message: "",
    urgency: "",
    knownDeadline: "",
    otherParties: "",
    ...(typeof window === "undefined" ? {} : readDraft(professionalId)),
  }));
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
