"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

import AccountShell from "@/components/account-shell";
import { ResendVerificationButton } from "@/components/verify-email-banner";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";

/** Invitation link from the email: sign in (or create an account) with the invited address,
 * then accept to join the firm's workspace. */
export default function JoinPage() {
  return (
    <Suspense fallback={null}>
      <JoinForm />
    </Suspense>
  );
}

function JoinForm() {
  const { t } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const sessionQuery = useSession();
  const token = params.get("token") ?? "";
  const here = `/join?token=${encodeURIComponent(token)}`;
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function accept() {
    setError(null);
    setBusy(true);
    try {
      await apiRequest("/api/v1/organizations/invitations/accept/", { method: "POST", body: { token } });
      await queryClient.invalidateQueries();
      router.push("/dashboard");
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("acct.failed"));
      setBusy(false);
    }
  }

  return (
    <AccountShell lead={t("acct.join.lead")} title={t("acct.join.title")}>
      {!token ? (
        <p className="field-error">{t("acct.set.noToken")}</p>
      ) : sessionQuery.isSuccess ? (
        <>
          <p>{t("acct.join.signedInAs", { email: sessionQuery.data.user.email })}</p>
          {!sessionQuery.data.user.is_email_verified && (
            <div className="service-notice">
              <p>{t("acct.join.verifyFirst")}</p>
              <ResendVerificationButton />
            </div>
          )}
          {error && <p className="field-error">{error}</p>}
          <button className="new-button auth-submit" disabled={busy} onClick={() => void accept()} type="button">
            {t("acct.join.accept")}
          </button>
          <p className="subtle small-note">{t("acct.join.wrongAccount")}</p>
        </>
      ) : sessionQuery.isError ? (
        <>
          <p>{t("acct.join.signInFirst")}</p>
          <Link className="new-button auth-submit" href={`/login?next=${encodeURIComponent(here)}`}>
            {t("login.submit")}
          </Link>
          <p className="auth-footer">
            {t("login.newHere")}{" "}
            <Link href={`/register?next=${encodeURIComponent(here)}`}>{t("login.createAccount")}</Link>
          </p>
        </>
      ) : null}
    </AccountShell>
  );
}
