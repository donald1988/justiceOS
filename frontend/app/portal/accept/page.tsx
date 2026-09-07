"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { apiRequest, ApiError } from "@/lib/api-client";

export default function ClientPortalAcceptPage() {
  const router = useRouter();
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
      setError(submitError instanceof ApiError ? String(submitError.detail) : "Invitation could not be accepted.");
    }
  }

  return (
    <main className="auth-shell">
      <div className="auth-card">
        <h1>Client portal invitation</h1>
        {success ? (
          <>
            <p className="subtle">Your access has been granted. Sign in to continue.</p>
            <button className="new-button auth-submit" onClick={() => router.push("/login")} type="button">
              Go to sign in
            </button>
          </>
        ) : (
          <form onSubmit={handleSubmit}>
            <label className="field-label" htmlFor="token">
              Invitation token
            </label>
            <input
              className="text-input"
              id="token"
              onChange={(event) => setToken(event.target.value)}
              value={token}
            />
            {error && <p className="field-error">{error}</p>}
            <button className="new-button auth-submit" type="submit">
              Accept invitation
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
