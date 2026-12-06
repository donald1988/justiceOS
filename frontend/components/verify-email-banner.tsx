"use client";

import { useState } from "react";
import { MailWarning } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";

export function ResendVerificationButton() {
  const { t } = useI18n();
  const [state, setState] = useState<"idle" | "sending" | "sent" | "limited">("idle");

  async function resend() {
    setState("sending");
    try {
      await apiRequest("/api/v1/auth/verify-email/resend/", { method: "POST" });
      setState("sent");
    } catch (failure) {
      setState(failure instanceof ApiError && failure.status === 429 ? "limited" : "idle");
    }
  }

  if (state === "sent") return <span className="subtle small-note">{t("acct.verify.sent")}</span>;
  return (
    <>
      <button className="small-button" disabled={state === "sending"} onClick={() => void resend()} type="button">
        {t("acct.verify.resend")}
      </button>
      {state === "limited" && <span className="field-error">{t("acct.verify.limited")}</span>}
    </>
  );
}

/** Reminder for signed-in people whose email address isn't confirmed yet. */
export default function VerifyEmailBanner() {
  const { t } = useI18n();
  const sessionQuery = useSession();
  const user = sessionQuery.data?.user;
  if (!user || user.is_email_verified) return null;
  return (
    <div className="verify-banner" role="status">
      <MailWarning size={16} aria-hidden="true" />
      <span>{t("acct.verify.banner", { email: user.email })}</span>
      <ResendVerificationButton />
    </div>
  );
}
