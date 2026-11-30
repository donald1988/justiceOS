"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n";
import type { AppNotification, Paginated } from "@/lib/types";

const POLL_MS = 60_000;

/** Header bell for the workspace and the client portal: unread badge + latest notices. */
export default function NotificationBell() {
  const { t, language } = useI18n();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const wrapperRef = useRef<HTMLDivElement | null>(null);

  const countQuery = useQuery({
    queryKey: ["notifications", "count"],
    queryFn: () => apiRequest<{ unread: number }>("/api/v1/notifications/unread-count/"),
    refetchInterval: POLL_MS,
  });
  const listQuery = useQuery({
    queryKey: ["notifications", "list"],
    queryFn: () => apiRequest<Paginated<AppNotification>>("/api/v1/notifications/?limit=15"),
    enabled: open,
  });

  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    function onClick(event: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onClick);
    };
  }, [open]);

  async function markRead(ids?: string[]) {
    await apiRequest("/api/v1/notifications/read/", { method: "POST", body: ids ? { ids } : {} });
    await queryClient.invalidateQueries({ queryKey: ["notifications"] });
  }

  function render(notification: AppNotification): string {
    const key = `notif.${notification.kind}.title` as MessageKey;
    const translated = t(key, notification.params as Record<string, string | number>);
    return translated === key ? notification.title : translated;
  }

  const unread = countQuery.data?.unread ?? 0;
  const items = listQuery.data?.results ?? [];

  return (
    <div className="notif-wrapper" ref={wrapperRef}>
      <button
        aria-expanded={open}
        aria-haspopup="true"
        aria-label={unread ? `${t("notif.label")} — ${t("notif.unread", { count: unread })}` : t("notif.label")}
        className="icon-button notif-button"
        onClick={() => setOpen((value) => !value)}
        type="button"
      >
        <Bell size={18} aria-hidden="true" />
        {unread > 0 && <span className="notif-badge">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div className="notif-panel" role="dialog" aria-label={t("notif.label")}>
          <div className="notif-head">
            <strong>{t("notif.label")}</strong>
            {unread > 0 && (
              <button className="link-button" onClick={() => void markRead()} type="button">
                {t("notif.markAll")}
              </button>
            )}
          </div>
          {listQuery.isSuccess && items.length === 0 && <p className="empty-state">{t("notif.empty")}</p>}
          <ul className="notif-list">
            {items.map((notification) => {
              const content = (
                <>
                  <span className="notif-title">{render(notification)}</span>
                  {notification.body && <span className="notif-body">{notification.body}</span>}
                  <time className="notif-time" dateTime={notification.created_at}>
                    {new Date(notification.created_at).toLocaleString(language, {
                      dateStyle: "medium",
                      timeStyle: "short",
                    })}
                  </time>
                </>
              );
              const onSelect = () => {
                if (!notification.is_read) void markRead([notification.id]);
                setOpen(false);
              };
              return (
                <li className={notification.is_read ? "notif-item" : "notif-item unread"} key={notification.id}>
                  {notification.link ? (
                    <Link href={notification.link} onClick={onSelect}>
                      {content}
                    </Link>
                  ) : (
                    <button onClick={onSelect} type="button">
                      {content}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
