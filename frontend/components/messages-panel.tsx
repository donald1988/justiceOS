"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Send } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { MatterMessage } from "@/lib/types";

/** A matter's private message thread. Shared by the firm-side and client-portal matter
 * pages — only `apiPath` and `viewerIsClient` differ between the two callers. */
export default function MessagesPanel({
  apiPath,
  queryKey,
  viewerIsClient,
  placeholder,
}: {
  apiPath: string;
  queryKey: unknown[];
  viewerIsClient: boolean;
  placeholder?: string;
}) {
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const [body, setBody] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSending, setIsSending] = useState(false);
  const threadEndRef = useRef<HTMLDivElement | null>(null);

  const messagesQuery = useQuery({
    queryKey,
    queryFn: () => apiRequest<MatterMessage[]>(apiPath),
  });
  const messages = messagesQuery.data ?? [];

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  async function handleSend(event: React.FormEvent) {
    event.preventDefault();
    if (!body.trim()) return;
    setError(null);
    setIsSending(true);
    try {
      await apiRequest(apiPath, { method: "POST", body: { body } });
      setBody("");
      await queryClient.invalidateQueries({ queryKey });
    } catch (submitError) {
      setError(
        submitError instanceof ApiError
          ? formatApiErrorDetail(submitError.detail)
          : t("msg.failed")
      );
    } finally {
      setIsSending(false);
    }
  }

  return (
    <section className="panel matters-panel chat-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">{t("msg.eyebrow")}</p>
          <h2>{viewerIsClient ? t("msg.askLawyer") : t("msg.askClient")}</h2>
        </div>
      </div>

      <div className="chat-thread">
        {messages.length === 0 && (
          <p className="empty-state">{t("msg.empty")}</p>
        )}
        {messages.map((message) => {
          const isMine = message.author_is_client === viewerIsClient;
          return (
            <div className="chat-exchange" key={message.id}>
              <div className={`chat-bubble ${isMine ? "chat-bubble-user" : "chat-bubble-ai"}`}>
                <span className="chat-meta">{message.author_name}</span>
                <p>{message.body}</p>
              </div>
            </div>
          );
        })}
        <div ref={threadEndRef} />
      </div>

      <form className="chat-composer" onSubmit={handleSend}>
        <label className="sr-only" htmlFor="message-body">
          {t("msg.label")}
        </label>
        <input
          className="text-input"
          id="message-body"
          onChange={(event) => setBody(event.target.value)}
          placeholder={placeholder ?? t("msg.placeholder")}
          value={body}
        />
        <button className="new-button" disabled={isSending} type="submit">
          <Send size={16} aria-hidden="true" /> {isSending ? t("msg.sending") : t("msg.send")}
        </button>
      </form>
      {error && <p className="field-error chat-error">{error}</p>}
    </section>
  );
}
