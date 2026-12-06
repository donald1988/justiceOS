"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CalendarClock,
  Info,
  SearchCheck,
  Sparkles,
  UserCheck,
  UserX,
} from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { usePracticeAreas } from "@/lib/reference";
import { useMemberships } from "@/lib/session";
import type {
  ConflictHit,
  ConflictScreen,
  DirectoryInquiry,
  InquiryTriage,
} from "@/lib/types";

function TriagePanel({ triage }: { triage: InquiryTriage }) {
  const { t, tEnum, language } = useI18n();
  // Practice-area names as used in the firm's country, in the reader's language.
  const membershipsQuery = useMemberships(true);
  const areasQuery = usePracticeAreas(membershipsQuery.data?.[0]?.organization.country ?? "");
  const areaName = triage.practice_area
    ? (areasQuery.data?.find((area) => area.code === triage.practice_area)?.display_name ??
      triage.practice_area)
    : t("inq.areaUnsure");
  return (
    <div className="triage-panel" aria-label={t("inq.triageLabel")}>
      <p className="triage-label">
        <Sparkles size={13} aria-hidden="true" /> {t("inq.triageLabel")}
        <small>
          {triage.provider === "anthropic" ? "Claude" : t("inq.triageLocal")} ·{" "}
          {new Date(triage.generated_at).toLocaleString(language)}
        </small>
      </p>
      {triage.summary && <p className="triage-summary">{triage.summary}</p>}
      <div className="inquiry-facts">
        <span className="inquiry-status">
          {t("inq.area", { area: areaName, confidence: tEnum("confidence", triage.confidence) })}
        </span>
        <span className={`inquiry-status ${triage.urgency === "URGENT" ? "declined" : ""}`}>
          {t("inq.urgencyLabel", { urgency: tEnum("urgency", triage.urgency).toLowerCase() })}
        </span>
      </div>
      {triage.urgency_signals.length > 0 && (
        <TriageList title={t("inq.whyUrgent")} items={triage.urgency_signals} />
      )}
      {triage.missing_information.length > 0 && (
        <TriageList title={t("inq.missing")} items={triage.missing_information} />
      )}
      {triage.suggested_questions.length > 0 && (
        <TriageList title={t("inq.questions")} items={triage.suggested_questions} />
      )}
    </div>
  );
}

function TriageList({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <strong className="triage-list-title">{title}</strong>
      <ul className="triage-list">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function HitList({ hits, tone }: { hits: ConflictHit[]; tone: "conflict" | "info" }) {
  const { t, tEnum } = useI18n();
  return (
    <ul className={`conflict-list ${tone}`}>
      {hits.map((hit, index) => (
        <li key={`${hit.source}-${hit.matched_name}-${index}`}>
          <strong>
            {hit.searched_name}
            {" "}
            {hit.searched_as === "other_party" ? t("inq.asOtherParty") : t("inq.asProspect")} ↔{" "}
            {hit.matched_name}
          </strong>
          <span>{hit.explanation}</span>
          {hit.matter_roles.length > 0 && (
            <span className="subtle">
              {hit.matter_roles
                .map((role) =>
                  t("inq.roleOn", { role: tEnum("role", role.role), matter: role.matter_title })
                )
                .join("; ")}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

/** One directory inquiry as the firm sees it: intake details, conflict check and decisions. */
export default function InquiryReview({ inquiry }: { inquiry: DirectoryInquiry }) {
  const queryClient = useQueryClient();
  const { t, language } = useI18n();
  const [screen, setScreen] = useState<ConflictScreen | null>(null);
  const [blocking, setBlocking] = useState<ConflictHit[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"screen" | "accept" | "decline" | "triage" | null>(null);
  const triage = "generated_at" in inquiry.ai_triage ? (inquiry.ai_triage as InquiryTriage) : null;

  async function runTriage() {
    setError(null);
    setBusy("triage");
    try {
      await apiRequest(`/api/v1/professionals/directory/inquiries/${inquiry.id}/triage/`, {
        method: "POST",
      });
      await queryClient.invalidateQueries({ queryKey: ["directory-inquiries"] });
    } catch (triageError) {
      setError(
        triageError instanceof ApiError ? formatApiErrorDetail(triageError.detail) : t("inq.triageFailed")
      );
    } finally {
      setBusy(null);
    }
  }

  async function runScreen() {
    setError(null);
    setBusy("screen");
    try {
      setScreen(
        await apiRequest<ConflictScreen>(
          `/api/v1/professionals/directory/inquiries/${inquiry.id}/conflicts/`
        )
      );
    } catch (screenError) {
      setError(
        screenError instanceof ApiError ? formatApiErrorDetail(screenError.detail) : t("inq.screenFailed")
      );
    } finally {
      setBusy(null);
    }
  }

  async function accept(conflictsReviewed: boolean) {
    setError(null);
    setBusy("accept");
    try {
      await apiRequest(`/api/v1/professionals/directory/inquiries/${inquiry.id}/accept/`, {
        method: "POST",
        body: { conflicts_reviewed: conflictsReviewed },
      });
      setBlocking(null);
      await queryClient.invalidateQueries({ queryKey: ["directory-inquiries"] });
      await queryClient.invalidateQueries({ queryKey: ["clients"] });
    } catch (acceptError) {
      const detail = acceptError instanceof ApiError ? acceptError.detail : null;
      if (
        acceptError instanceof ApiError &&
        acceptError.status === 409 &&
        detail &&
        typeof detail === "object" &&
        (detail as { code?: string }).code === "conflicts_found"
      ) {
        setBlocking((detail as { conflicts: ConflictHit[] }).conflicts);
      } else {
        setError(detail ? formatApiErrorDetail(detail) : t("inq.acceptFailed"));
      }
    } finally {
      setBusy(null);
    }
  }

  async function decline() {
    const reason = window.prompt(t("inq.declinePrompt"), "");
    if (reason === null) return;
    setError(null);
    setBusy("decline");
    try {
      await apiRequest(`/api/v1/professionals/directory/inquiries/${inquiry.id}/decline/`, {
        method: "POST",
        body: { reason },
      });
      await queryClient.invalidateQueries({ queryKey: ["directory-inquiries"] });
    } catch (declineError) {
      setError(
        declineError instanceof ApiError ? formatApiErrorDetail(declineError.detail) : t("inq.declineFailed")
      );
    } finally {
      setBusy(null);
    }
  }

  const isOpen = inquiry.status === "NEW";

  return (
    <article className="inquiry-card">
      <div className="inquiry-head">
        <div>
          <strong>{inquiry.name}</strong>{" "}
          <small className="subtle">
            {inquiry.email}
            {inquiry.phone ? `, ${inquiry.phone}` : ""} ·{" "}
            {new Date(inquiry.created_at).toLocaleDateString(language)}
          </small>
        </div>
        <span className="inquiry-actions">
          {inquiry.status === "ACCEPTED" && <span className="status-pill confirmed">{t("inq.clientPill")}</span>}
          {inquiry.status === "DECLINED" && <span className="inquiry-status declined">{t("inq.declined")}</span>}
          {inquiry.urgency === "URGENT" && <span className="inquiry-status declined">{t("inq.urgent")}</span>}
        </span>
      </div>

      <div className="inquiry-facts">
        {inquiry.practice_area_name && <span className="inquiry-status">{inquiry.practice_area_name}</span>}
        {inquiry.urgency && inquiry.urgency !== "URGENT" && (
          <span className="inquiry-status">{t(`intake.urgency.${inquiry.urgency}`)}</span>
        )}
        {inquiry.known_deadline && (
          <span className="inquiry-status">
            <CalendarClock size={11} aria-hidden="true" />{" "}
            {t("inq.dateGiven", { date: inquiry.known_deadline })}
          </span>
        )}
      </div>
      <p className="inquiry-message">{inquiry.message}</p>
      {inquiry.matter_jurisdiction_name && (
        <p className="subtle small-note">
          {t("match.matterJurisdiction")} <strong>{inquiry.matter_jurisdiction_name}</strong>
        </p>
      )}
      {inquiry.intake_answers.length > 0 && (
        <dl className="intake-answers">
          {inquiry.intake_answers.map((row) => (
            <div key={row.id}>
              <dt>{row.label}</dt>
              <dd>{typeof row.value === "boolean" ? (row.value ? t("intake.yes") : t("intake.no")) : String(row.value)}</dd>
            </div>
          ))}
        </dl>
      )}
      {inquiry.other_parties.length > 0 && (
        <p className="subtle small-note">
          {t("inq.otherParties", { names: inquiry.other_parties.join(", ") })}
        </p>
      )}

      {triage && <TriagePanel triage={triage} />}

      {screen && (
        <div className="conflict-result">
          {screen.conflicts.length === 0 ? (
            <p className="conflict-clear">
              <SearchCheck size={14} aria-hidden="true" /> {t("inq.noConflicts")}
            </p>
          ) : (
            <>
              <p className="conflict-warning">
                <AlertTriangle size={14} aria-hidden="true" />{" "}
                {screen.conflicts.length === 1
                  ? t("inq.conflictsOne")
                  : t("inq.conflictsMany", { count: screen.conflicts.length })}
              </p>
              <HitList hits={screen.conflicts} tone="conflict" />
            </>
          )}
          {screen.info.length > 0 && (
            <>
              <p className="conflict-info">
                <Info size={14} aria-hidden="true" /> {t("inq.forInfo")}
              </p>
              <HitList hits={screen.info} tone="info" />
            </>
          )}
          <p className="subtle small-note">{screen.notice}</p>
        </div>
      )}

      {blocking && (
        <div className="conflict-result" role="alert">
          <p className="conflict-warning">
            <AlertTriangle size={14} aria-hidden="true" /> {t("inq.paused")}
          </p>
          <HitList hits={blocking} tone="conflict" />
          <div className="inquiry-actions">
            <button
              className="small-button primary"
              disabled={busy !== null}
              onClick={() => accept(true)}
              type="button"
            >
              {t("inq.reviewedAccept")}
            </button>
            <button className="small-button" onClick={() => setBlocking(null)} type="button">
              {t("ws.cancel")}
            </button>
          </div>
        </div>
      )}

      {error && <p className="field-error">{error}</p>}

      {isOpen && !blocking && (
        <div className="inquiry-actions">
          <button className="small-button" disabled={busy !== null} onClick={runTriage} type="button">
            <Sparkles size={14} aria-hidden="true" />{" "}
            {busy === "triage"
              ? t("inq.analysing")
              : triage
                ? t("inq.refreshTriage")
                : t("inq.suggestTriage")}
          </button>
          <button className="small-button" disabled={busy !== null} onClick={runScreen} type="button">
            <SearchCheck size={14} aria-hidden="true" /> {busy === "screen" ? t("inq.checking") : t("inq.checkConflicts")}
          </button>
          {inquiry.can_accept && (
            <button
              className="small-button primary"
              disabled={busy !== null}
              onClick={() => accept(false)}
              type="button"
            >
              <UserCheck size={14} aria-hidden="true" /> {busy === "accept" ? t("inq.working") : t("inq.accept")}
            </button>
          )}
          {inquiry.can_decline && (
            <button className="small-button" disabled={busy !== null} onClick={decline} type="button">
              <UserX size={14} aria-hidden="true" /> {t("inq.decline")}
            </button>
          )}
        </div>
      )}
    </article>
  );
}
