"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Copy, ShieldCheck } from "lucide-react";

import AccountShell, { landingPath } from "@/components/account-shell";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";

type Enrollment = { secret: string; otpauth_url: string };

/** Two-factor authentication setup with any authenticator app (TOTP). Required when the firm's
 * security policy says so. */
export default function SecurityPage() {
  const { t } = useI18n();
  const router = useRouter();
  const queryClient = useQueryClient();
  const sessionQuery = useSession();
  const [enrollment, setEnrollment] = useState<Enrollment | null>(null);
  const [code, setCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      await action();
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("acct.failed"));
    } finally {
      setBusy(false);
    }
  }

  const start = () =>
    run(async () => setEnrollment(await apiRequest<Enrollment>("/api/v1/auth/mfa/enroll/", { method: "POST" })));

  const confirm = (event: React.FormEvent) => {
    event.preventDefault();
    void run(async () => {
      const result = await apiRequest<{ recovery_codes: string[] }>("/api/v1/auth/mfa/confirm/", {
        method: "POST",
        body: { code: code.trim() },
      });
      setRecoveryCodes(result.recovery_codes);
      await queryClient.invalidateQueries();
    });
  };

  if (sessionQuery.isError) {
    router.replace("/login?next=/account/security");
    return null;
  }

  return (
    <AccountShell lead={t("acct.mfa.lead")} title={t("acct.mfa.title")}>
      {recoveryCodes ? (
        <>
          <p className="service-notice" role="status">
            <ShieldCheck size={15} aria-hidden="true" /> {t("acct.mfa.enabled")}
          </p>
          <p>{t("acct.mfa.recoveryLead")}</p>
          <pre className="recovery-codes">{recoveryCodes.join("\n")}</pre>
          <button
            className="small-button"
            onClick={() => void navigator.clipboard?.writeText(recoveryCodes.join("\n"))}
            type="button"
          >
            <Copy size={13} aria-hidden="true" /> {t("acct.mfa.copyCodes")}
          </button>
          <button
            className="new-button auth-submit"
            onClick={() => void landingPath(null).then((path) => router.push(path))}
            type="button"
          >
            {t("acct.mfa.continue")}
          </button>
        </>
      ) : !enrollment ? (
        <>
          <ol className="mfa-steps">
            <li>{t("acct.mfa.step1")}</li>
            <li>{t("acct.mfa.step2")}</li>
            <li>{t("acct.mfa.step3")}</li>
          </ol>
          {error && <p className="field-error">{error}</p>}
          <button className="new-button auth-submit" disabled={busy} onClick={() => void start()} type="button">
            {t("acct.mfa.start")}
          </button>
        </>
      ) : (
        <form onSubmit={confirm}>
          <p>{t("acct.mfa.addKey")}</p>
          <p className="mfa-secret">
            <code>{enrollment.secret.replace(/(.{4})/g, "$1 ").trim()}</code>
          </p>
          <p className="subtle small-note">
            {t("acct.mfa.orOpen")} <a href={enrollment.otpauth_url}>{t("acct.mfa.openApp")}</a>
          </p>
          <label className="field-label" htmlFor="mfa-confirm-code">
            {t("acct.mfa.enterCode")}
          </label>
          <input
            autoComplete="one-time-code"
            className="text-input"
            id="mfa-confirm-code"
            inputMode="numeric"
            maxLength={6}
            onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))}
            value={code}
          />
          {error && <p className="field-error">{error}</p>}
          <button className="new-button auth-submit" disabled={busy || code.length !== 6} type="submit">
            {t("acct.mfa.confirm")}
          </button>
        </form>
      )}
      <p className="auth-footer">
        <Link href="/dashboard">{t("acct.mfa.later")}</Link>
      </p>
    </AccountShell>
  );
}
