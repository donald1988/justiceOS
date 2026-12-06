"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Scale, Sparkles } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { AIOutput, JurisdictionOption } from "@/lib/types";

const STATUS_CLASS: Record<AIOutput["status"], string> = {
  GENERATED: "generated",
  NEEDS_REVIEW: "needs-review",
  APPROVED: "approved",
  REJECTED: "rejected",
  SUPERSEDED: "superseded",
};

export default function AIPanel({ matterId }: { matterId: string }) {
  const queryClient = useQueryClient();
  const { t, tEnum, language } = useI18n();
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isAsking, setIsAsking] = useState(false);
  const [decidingId, setDecidingId] = useState<string | null>(null);
  const threadEndRef = useRef<HTMLDivElement | null>(null);
  const jurisdictionRef = useRef<HTMLSelectElement | null>(null);
  // null = not chosen in this session yet: fall back to the matter's governing-law link.
  const [choice, setChoice] = useState<string | null>(null);
  const [needsJurisdiction, setNeedsJurisdiction] = useState(false);

  const jurisdictionQuery = useQuery({
    queryKey: ["ai-jurisdiction", matterId],
    queryFn: () =>
      apiRequest<{ current: JurisdictionOption | null; options: JurisdictionOption[] }>(
        `/api/v1/ai/matters/${matterId}/jurisdiction/`
      ),
  });
  const options = jurisdictionQuery.data?.options ?? [];
  const jurisdiction = choice ?? jurisdictionQuery.data?.current?.code ?? "";

  const outputsQuery = useQuery({
    queryKey: ["ai-outputs", matterId],
    queryFn: () => apiRequest<AIOutput[]>(`/api/v1/ai/matters/${matterId}/outputs/`),
  });

  // Outputs come back newest-first (AIOutput's default ordering); a chat thread reads
  // oldest-to-newest, top-to-bottom.
  const outputs = [...(outputsQuery.data ?? [])].reverse();

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [outputs.length]);

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["ai-outputs", matterId] });
  }

  async function handleAsk(event: React.FormEvent) {
    event.preventDefault();
    if (!query.trim()) return;
    setError(null);
    setNeedsJurisdiction(false);
    setIsAsking(true);
    try {
      await apiRequest(`/api/v1/ai/matters/${matterId}/ask/`, {
        method: "POST",
        body: { query, jurisdiction },
      });
      setQuery("");
      await refresh();
    } catch (submitError) {
      if (submitError instanceof ApiError && submitError.status === 409) {
        // The question is about the law itself and no governing law is set: ask, don't guess.
        setNeedsJurisdiction(true);
        jurisdictionRef.current?.focus();
        return;
      }
      setError(
        submitError instanceof ApiError
          ? formatApiErrorDetail(submitError.detail)
          : t("ai.askFailed")
      );
    } finally {
      setIsAsking(false);
    }
  }

  async function handleDecision(outputId: string, decision: "APPROVED" | "REJECTED") {
    setError(null);
    setDecidingId(outputId);
    try {
      await apiRequest(`/api/v1/ai/outputs/${outputId}/approve/`, {
        method: "POST",
        body: { decision },
      });
      await refresh();
    } catch (submitError) {
      setError(
        submitError instanceof ApiError
          ? formatApiErrorDetail(submitError.detail)
          : t("ai.decisionFailed")
      );
    } finally {
      setDecidingId(null);
    }
  }

  return (
    <section className="panel matters-panel chat-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">{t("ai.eyebrow")}</p>
          <h2>{t("ai.title")}</h2>
        </div>
      </div>

      <div className="chat-thread">
        {outputs.length === 0 && (
          <p className="empty-state">{t("ai.empty")}</p>
        )}
        {outputs.map((output) => (
          <div className="chat-exchange" key={output.id}>
            <div className="chat-bubble chat-bubble-user">
              <span>{output.query || t("ai.noQuestion")}</span>
            </div>
            <div className="chat-bubble chat-bubble-ai">
              <span className={`status-pill ${STATUS_CLASS[output.status]}`}>
                {tEnum("aiStatus", output.status)}
              </span>
              <p>{output.content}</p>
              {output.jurisdiction_name && (
                <span className="chat-meta">
                  <Scale size={12} aria-hidden="true" /> {t("ai.answeredUnder", { name: output.jurisdiction_name })}
                </span>
              )}
              {output.citations.some((citation) => citation.legal_source) && (
                <ul className="legal-sources">
                  {output.citations.map((citation) =>
                    citation.legal_source ? (
                      <li key={citation.id}>
                        <a href={citation.legal_source.url} rel="noopener noreferrer" target="_blank">
                          {citation.legal_source.citation || citation.legal_source.title}
                        </a>{" "}
                        <small>
                          {citation.legal_source.jurisdiction_name} ·{" "}
                          {tEnum("legalSourceType", citation.legal_source.source_type)} ·{" "}
                          {t("ai.retrievedOn", {
                            date: new Date(citation.legal_source.retrieved_at).toLocaleDateString(language),
                          })}
                        </small>
                      </li>
                    ) : null
                  )}
                </ul>
              )}
              <span className="chat-meta">
                {output.citations.length === 1
                  ? t("ai.sourcesOne")
                  : t("ai.sourcesMany", { count: output.citations.length })}
              </span>
              {(output.status === "GENERATED" || output.status === "NEEDS_REVIEW") && (
                <span className="row-actions">
                  <button
                    className="small-button primary"
                    disabled={decidingId === output.id}
                    onClick={() => handleDecision(output.id, "APPROVED")}
                    type="button"
                  >
                    {t("ai.approve")}
                  </button>
                  <button
                    className="small-button"
                    disabled={decidingId === output.id}
                    onClick={() => handleDecision(output.id, "REJECTED")}
                    type="button"
                  >
                    {t("ai.reject")}
                  </button>
                </span>
              )}
            </div>
          </div>
        ))}
        <div ref={threadEndRef} />
      </div>

      <div className="ai-jurisdiction">
        <label className="field-label" htmlFor="ai-jurisdiction">
          <Scale size={14} aria-hidden="true" /> {t("ai.governingLaw")}
        </label>
        <select
          aria-describedby="ai-jurisdiction-hint"
          aria-invalid={needsJurisdiction || undefined}
          className="text-input"
          id="ai-jurisdiction"
          onChange={(event) => {
            setChoice(event.target.value);
            setNeedsJurisdiction(false);
          }}
          ref={jurisdictionRef}
          value={jurisdiction}
        >
          <option value="">{t("ai.governingLawNone")}</option>
          {options.map((option) => (
            <option key={option.code} value={option.code}>
              {option.display_name}
            </option>
          ))}
        </select>
        <p className={needsJurisdiction ? "field-error" : "subtle small-note"} id="ai-jurisdiction-hint" role={needsJurisdiction ? "alert" : undefined}>
          {needsJurisdiction ? t("ai.jurisdictionRequired") : t("ai.governingLawHint")}
        </p>
      </div>

      <form className="chat-composer" onSubmit={handleAsk}>
        <label className="sr-only" htmlFor="ai-query">
          {t("ai.question")}
        </label>
        <input
          className="text-input"
          id="ai-query"
          onChange={(event) => setQuery(event.target.value)}
          placeholder={t("ai.placeholder")}
          value={query}
        />
        <button className="new-button" disabled={isAsking} type="submit">
          <Sparkles size={16} aria-hidden="true" /> {isAsking ? t("ai.asking") : t("ai.ask")}
        </button>
      </form>
      {error && <p className="field-error chat-error">{error}</p>}
    </section>
  );
}
