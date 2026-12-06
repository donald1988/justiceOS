"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, XCircle } from "lucide-react";

import AccountShell from "@/components/account-shell";
import { ResendVerificationButton } from "@/components/verify-email-banner";
import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";

/** Opened from the confirmation email: confirms the address in one step. */
export default function VerifyEmailPage() {
  return (
    <Suspense fallback={null}>
      <VerifyEmail />
    </Suspense>
  );
}

function VerifyEmail() {
  const { t } = useI18n();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const sessionQuery = useSession();
  const token = params.get("token") ?? "";
  const [state, setState] = useState<"working" | "done" | "failed">(token ? "working" : "failed");
  const started = useRef(false);

  useEffect(() => {
    // Tokens are single-use: run once even under React's development double effects.
    if (!token || started.current) return;
    started.current = true;
    apiRequest("/api/v1/auth/verify-email/", { method: "POST", body: { token } })
      .then(async () => {
        setState("done");
        await queryClient.invalidateQueries({ queryKey: ["session"] });
      })
      .catch(() => setState("failed"));
  }, [token, queryClient]);

  const signedIn = sessionQuery.isSuccess;
  const alreadyVerified = sessionQuery.data?.user.is_email_verified;

  return (
    <AccountShell title={t("acct.verify.title")}>
      {state === "working" && <p className="subtle">{t("acct.verify.working")}</p>}
      {state === "done" && (
        <>
          <p className="service-notice" role="status">
            <CheckCircle2 size={15} aria-hidden="true" /> {t("acct.verify.done")}
          </p>
          <Link className="new-button auth-submit" href={signedIn ? "/dashboard" : "/login"}>
            {signedIn ? t("acct.mfa.continue") : t("login.submit")}
          </Link>
        </>
      )}
      {state === "failed" &&
        (alreadyVerified ? (
          <p className="service-notice" role="status">
            <CheckCircle2 size={15} aria-hidden="true" /> {t("acct.verify.already")}
          </p>
        ) : (
          <>
            <p className="field-error">
              <XCircle size={15} aria-hidden="true" /> {t("acct.verify.failed")}
            </p>
            {signedIn ? (
              <ResendVerificationButton />
            ) : (
              <p>
                {t("acct.verify.signInToResend")} <Link href="/login?next=/verify-email">{t("login.submit")}</Link>
              </p>
            )}
          </>
        ))}
    </AccountShell>
  );
}
