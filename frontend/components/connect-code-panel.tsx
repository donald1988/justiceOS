"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, KeyRound, RefreshCw } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

/** The client's one-time code to give their lawyer, who uses it to connect this account to the
 * firm's client file. Renewing it makes the old code stop working immediately. */
export default function ConnectCodePanel() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const codeQuery = useQuery({
    queryKey: ["connect-code"],
    queryFn: () => apiRequest<{ code: string }>("/api/v1/client-portal/connect-code/"),
  });
  const code = codeQuery.data?.code ?? "";

  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard blocked: the code is on screen to copy by hand.
    }
  }

  async function renew() {
    if (!window.confirm(t("portal.code.renewConfirm"))) return;
    setBusy(true);
    try {
      const fresh = await apiRequest<{ code: string }>("/api/v1/client-portal/connect-code/", {
        method: "POST",
      });
      queryClient.setQueryData(["connect-code"], fresh);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel matters-panel connect-code-panel">
      <div className="panel-heading">
        <h2>
          <KeyRound size={16} aria-hidden="true" /> {t("portal.code.title")}
        </h2>
      </div>
      <p className="subtle">{t("portal.code.lead")}</p>
      <p className="connect-code" aria-live="polite">
        {code || "····-····"}
      </p>
      <span className="row-actions">
        <button className="small-button primary" disabled={!code} onClick={() => void copy()} type="button">
          <Copy size={13} aria-hidden="true" /> {copied ? t("portal.code.copied") : t("portal.code.copy")}
        </button>
        <button className="small-button" disabled={busy || !code} onClick={() => void renew()} type="button">
          <RefreshCw size={13} aria-hidden="true" /> {t("portal.code.renew")}
        </button>
      </span>
    </section>
  );
}
