"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

export default function ClientPortalAcceptPage() {
  const router = useRouter();
  const { t } = useI18n();
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/clients/portal-invitations/accept/", { method: "POST", body: { token } });
      setSuccess(true);
    } catch (submitError) {
      setError(submitError instanceof ApiError ? String(submitError.detail) : t("portal.acceptFailed"));
    }
  }

  return (
    <main className="auth-shell">
      <div className="auth-card">
        <h1>{t("portal.inviteTitle")}</h1>
        {success ? (
          <>
            <p className="subtle">{t("portal.inviteGranted")}</p>
            <button className="new-button auth-submit" onClick={() => router.push("/login")} type="button">
              {t("portal.goSignIn")}
            </button>
          </>
        ) : (
          <form onSubmit={handleSubmit}>
            <label className="field-label" htmlFor="token">
              {t("portal.token")}
            </label>
            <input
              className="text-input"
              id="token"
              onChange={(event) => setToken(event.target.value)}
              value={token}
            />
            {error && <p className="field-error">{error}</p>}
            <button className="new-button auth-submit" type="submit">
              {t("portal.accept")}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
