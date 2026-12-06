"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

import AccountShell, { landingPath } from "@/components/account-shell";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";

/** Change password; required right after signing in with an admin-set temporary password. */
export default function ChangePasswordPage() {
  return (
    <Suspense fallback={null}>
      <ChangePasswordForm />
    </Suspense>
  );
}

function ChangePasswordForm() {
  const { t } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const sessionQuery = useSession();
  const forced = Boolean(sessionQuery.data?.user.must_change_password);
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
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
      await apiRequest("/api/v1/auth/password/change/", {
        method: "POST",
        body: { current_password: current, new_password: password },
      });
      await queryClient.invalidateQueries({ queryKey: ["session"] });
      router.push(await landingPath(params.get("next")));
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("acct.failed"));
      setBusy(false);
    }
  }

  if (sessionQuery.isError) {
    router.replace("/login");
    return null;
  }

  return (
    <AccountShell
      lead={forced ? t("acct.change.forcedLead") : t("acct.change.lead")}
      title={t("acct.change.title")}
    >
      <form onSubmit={submit}>
        <label className="field-label" htmlFor="current-password">
          {forced ? t("acct.change.temporary") : t("acct.change.current")}
        </label>
        <input
          autoComplete="current-password"
          className="text-input"
          id="current-password"
          onChange={(event) => setCurrent(event.target.value)}
          required
          type="password"
          value={current}
        />
        <label className="field-label" htmlFor="change-new">
          {t("acct.password.new")}
        </label>
        <input
          autoComplete="new-password"
          className="text-input"
          id="change-new"
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
        <label className="field-label" htmlFor="change-confirm">
          {t("acct.password.confirm")}
        </label>
        <input
          autoComplete="new-password"
          className="text-input"
          id="change-confirm"
          onChange={(event) => setConfirm(event.target.value)}
          required
          type="password"
          value={confirm}
        />
        <p className="subtle small-note">{t("acct.password.rules")}</p>
        {error && <p className="field-error">{error}</p>}
        <button className="new-button auth-submit" disabled={busy || !current || !password} type="submit">
          {t("acct.change.submit")}
        </button>
      </form>
    </AccountShell>
  );
}
