"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import AccountShell from "@/components/account-shell";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

/** Opened from the email link: a new member's first password, or a reset. */
export default function SetPasswordPage() {
  return (
    <Suspense fallback={null}>
      <SetPasswordForm />
    </Suspense>
  );
}

function SetPasswordForm() {
  const { t } = useI18n();
  const params = useSearchParams();
  const token = params.get("token") ?? "";
  const welcome = params.get("welcome") === "1";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (password !== confirm) {
      setError(t("acct.password.mismatch"));
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await apiRequest("/api/v1/auth/password-reset/confirm/", { method: "POST", body: { token, password } });
      setDone(true);
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("acct.failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AccountShell
      lead={welcome ? t("acct.set.welcomeLead") : t("acct.set.lead")}
      title={welcome ? t("acct.set.welcomeTitle") : t("acct.set.title")}
    >
      {!token ? (
        <p className="field-error">{t("acct.set.noToken")}</p>
      ) : done ? (
        <>
          <p className="service-notice" role="status">
            {t("acct.set.done")}
          </p>
          <Link className="new-button auth-submit" href="/login">
            {t("login.submit")}
          </Link>
        </>
      ) : (
        <form onSubmit={submit}>
          <label className="field-label" htmlFor="new-password">
            {t("acct.password.new")}
          </label>
          <input
            autoComplete="new-password"
            className="text-input"
            id="new-password"
            minLength={8}
            onChange={(event) => setPassword(event.target.value)}
            required
            type="password"
            value={password}
          />
          <label className="field-label" htmlFor="confirm-password">
            {t("acct.password.confirm")}
          </label>
          <input
            autoComplete="new-password"
            className="text-input"
            id="confirm-password"
            onChange={(event) => setConfirm(event.target.value)}
            required
            type="password"
            value={confirm}
          />
          <p className="subtle small-note">{t("acct.password.rules")}</p>
          {error && <p className="field-error">{error}</p>}
          <button className="new-button auth-submit" disabled={busy || !password} type="submit">
            {t("acct.set.submit")}
          </button>
        </form>
      )}
    </AccountShell>
  );
}
