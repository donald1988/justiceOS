"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Send } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import type { MatterMessage } from "@/lib/types";

/** A matter's private message thread. Shared by the firm-side and client-portal matter
 * pages — only `apiPath` and `viewerIsClient` differ between the two callers. */
export default function MessagesPanel({
  apiPath,
  queryKey,
  viewerIsClient,
  placeholder = "Type a message...",
}: {
  apiPath: string;
  queryKey: unknown[];
  viewerIsClient: boolean;
  placeholder?: string;
}) {
  const queryClient = useQueryClient();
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
          : "Could not send message."
      );
    } finally {
      setIsSending(false);
    }
  }

  return (
    <section className="panel matters-panel chat-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Secure messages</p>
          <h2>Ask your {viewerIsClient ? "lawyer" : "client"}</h2>
        </div>
      </div>

      <div className="chat-thread">
        {messages.length === 0 && (
          <p className="empty-state">No messages yet. Send one below.</p>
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
          Message
        </label>
        <input
          className="text-input"
          id="message-body"
          onChange={(event) => setBody(event.target.value)}
          placeholder={placeholder}
          value={body}
        />
        <button className="new-button" disabled={isSending} type="submit">
          <Send size={16} aria-hidden="true" /> {isSending ? "Sending..." : "Send"}
        </button>
      </form>
      {error && <p className="field-error chat-error">{error}</p>}
    </section>
  );
}
