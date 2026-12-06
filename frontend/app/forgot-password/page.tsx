"use client";

import Link from "next/link";
import { useState } from "react";
import { Mail } from "lucide-react";

import AccountShell from "@/components/account-shell";
import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

export default function ForgotPasswordPage() {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await apiRequest("/api/v1/auth/password-reset/", { method: "POST", body: { email } });
    } finally {
      // Same answer whether or not the address has an account (no account discovery).
      setSent(true);
      setBusy(false);
    }
  }

  return (
    <AccountShell lead={t("acct.forgot.lead")} title={t("acct.forgot.title")}>
      {sent ? (
        <p className="service-notice" role="status">
          {t("acct.forgot.sent")}
        </p>
      ) : (
        <form onSubmit={submit}>
          <label className="field-label" htmlFor="forgot-email">
            {t("common.email")}
          </label>
          <div className="input-group">
            <Mail className="input-icon" size={16} aria-hidden="true" />
            <input
              autoComplete="email"
              className="text-input has-icon"
              id="forgot-email"
              onChange={(event) => setEmail(event.target.value)}
              required
              type="email"
              value={email}
            />
          </div>
          <button className="new-button auth-submit" disabled={busy || !email} type="submit">
            {t("acct.forgot.submit")}
          </button>
        </form>
      )}
      <p className="auth-footer">
        <Link href="/login">{t("acct.backToLogin")}</Link>
      </p>
    </AccountShell>
  );
}
