"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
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

  const outputsQuery = useQuery({
    queryKey: ["ai-outputs", matterId],
    queryFn: () => apiRequest<AIOutput[]>(`/api/v1/ai/matters/${matterId}/outputs/`),
  });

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
      setError(submitError instanceof ApiError ? String(submitError.detail) : "Could not ask AI assistant.");
    } finally {
      setIsAsking(false);
    }
  }

  async function handleDecision(outputId: string, decision: "APPROVED" | "REJECTED") {
    setError(null);
    setDecidingId(outputId);
    try {
      await apiRequest(`/api/v1/ai/outputs/${outputId}/approve/`, { method: "POST", body: { decision } });
      await refresh();
    } catch (submitError) {
      setError(submitError instanceof ApiError ? String(submitError.detail) : "Could not record decision.");
    } finally {
      setDecidingId(null);
    }
  }

  const outputs = outputsQuery.data ?? [];

  return (
    <section className="panel matters-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">AI assistant</p>
          <h2>Ask about this matter</h2>
        </div>
      </div>
      <form className="simple-form" onSubmit={handleAsk}>
        <label className="field-label" htmlFor="ai-query">
          Question
        </label>
        <input
          className="text-input"
          id="ai-query"
          onChange={(event) => setQuery(event.target.value)}
          placeholder="e.g. Does the lease establish a landlord duty to maintain heating?"
          value={query}
        />
        {error && <p className="field-error">{error}</p>}
        <button className="new-button auth-submit" disabled={isAsking} type="submit">
          <Sparkles size={16} aria-hidden="true" /> {isAsking ? "Asking..." : "Ask AI"}
        </button>
      </form>

      <div className="matter-list">
        {outputs.length === 0 && <p className="empty-state">No AI answers yet for this matter.</p>}
        {outputs.map((output) => (
          <article className="matter-row ai-row" key={output.id}>
            <span className="matter-status" aria-hidden="true" />
            <div className="matter-info">
              <strong>{output.content}</strong>
              <span className="matter-info-meta">
                <span className={`status-pill ${STATUS_CLASS[output.status]}`}>{STATUS_LABEL[output.status]}</span>
                {output.citations.length} source{output.citations.length === 1 ? "" : "s"} cited
              </span>
            </div>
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
          </article>
        ))}
      </div>
    </section>
  );
}
