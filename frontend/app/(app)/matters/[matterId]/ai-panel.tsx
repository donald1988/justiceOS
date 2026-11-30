"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { AIOutput } from "@/lib/types";

const STATUS_CLASS: Record<AIOutput["status"], string> = {
  GENERATED: "generated",
  NEEDS_REVIEW: "needs-review",
  APPROVED: "approved",
  REJECTED: "rejected",
  SUPERSEDED: "superseded",
};

export default function AIPanel({ matterId }: { matterId: string }) {
  const queryClient = useQueryClient();
  const { t, tEnum } = useI18n();
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isAsking, setIsAsking] = useState(false);
  const [decidingId, setDecidingId] = useState<string | null>(null);
  const threadEndRef = useRef<HTMLDivElement | null>(null);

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
    setIsAsking(true);
    try {
      await apiRequest(`/api/v1/ai/matters/${matterId}/ask/`, { method: "POST", body: { query } });
      setQuery("");
      await refresh();
    } catch (submitError) {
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
