"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import type { AIOutput } from "@/lib/types";

const STATUS_LABEL: Record<AIOutput["status"], string> = {
  GENERATED: "Generated",
  NEEDS_REVIEW: "Needs review",
  APPROVED: "Approved",
  REJECTED: "Rejected",
  SUPERSEDED: "Superseded",
};

const STATUS_CLASS: Record<AIOutput["status"], string> = {
  GENERATED: "generated",
  NEEDS_REVIEW: "needs-review",
  APPROVED: "approved",
  REJECTED: "rejected",
  SUPERSEDED: "superseded",
};

export default function AIPanel({ matterId }: { matterId: string }) {
  const queryClient = useQueryClient();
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
          : "Could not ask AI assistant."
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
          : "Could not record decision."
      );
    } finally {
      setDecidingId(null);
    }
  }

  return (
    <section className="panel matters-panel chat-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">AI assistant</p>
          <h2>Ask about this matter</h2>
        </div>
      </div>

      <div className="chat-thread">
        {outputs.length === 0 && (
          <p className="empty-state">
            Ask a question below to get a cited, attorney-reviewable answer.
          </p>
        )}
        {outputs.map((output) => (
          <div className="chat-exchange" key={output.id}>
            <div className="chat-bubble chat-bubble-user">
              <span>{output.query || "(question not recorded)"}</span>
            </div>
            <div className="chat-bubble chat-bubble-ai">
              <span className={`status-pill ${STATUS_CLASS[output.status]}`}>
                {STATUS_LABEL[output.status]}
              </span>
              <p>{output.content}</p>
              <span className="chat-meta">
                {output.citations.length} source{output.citations.length === 1 ? "" : "s"} cited
              </span>
              {(output.status === "GENERATED" || output.status === "NEEDS_REVIEW") && (
                <span className="row-actions">
                  <button
                    className="small-button primary"
                    disabled={decidingId === output.id}
                    onClick={() => handleDecision(output.id, "APPROVED")}
                    type="button"
                  >
                    Approve
                  </button>
                  <button
                    className="small-button"
                    disabled={decidingId === output.id}
                    onClick={() => handleDecision(output.id, "REJECTED")}
                    type="button"
                  >
                    Reject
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
          Question
        </label>
        <input
          className="text-input"
          id="ai-query"
          onChange={(event) => setQuery(event.target.value)}
          placeholder="e.g. Does the lease establish a landlord duty to maintain heating?"
          value={query}
        />
        <button className="new-button" disabled={isAsking} type="submit">
          <Sparkles size={16} aria-hidden="true" /> {isAsking ? "Asking..." : "Ask"}
        </button>
      </form>
      {error && <p className="field-error chat-error">{error}</p>}
    </section>
  );
}
