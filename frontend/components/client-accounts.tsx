"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, UserCheck } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

type Account = { id: string; name: string; email: string; connected_at: string | null };
type Preview = { name: string; email: string; already_connected: boolean };

/** Connect the client's own JusticeOS account to this client file, using the one-time code
 * the client sees in their portal. Accounts can't be searched: the code is the client's consent. */
export default function ClientAccounts({ clientId }: { clientId: string }) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [code, setCode] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const accountsKey = ["client-accounts", clientId];
  const accountsQuery = useQuery({
    queryKey: accountsKey,
    queryFn: () => apiRequest<Account[]>(`/api/v1/clients/${clientId}/accounts/`),
  });

  async function run(action: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      await action();
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("clients.accounts.failed"));
    } finally {
      setBusy(false);
    }
  }

  const check = (event: React.FormEvent) => {
    event.preventDefault();
    void run(async () => {
      setPreview(
        await apiRequest<Preview>(`/api/v1/clients/${clientId}/accounts/preview/`, {
          method: "POST",
          body: { code },
        })
      );
    });
  };

  const connect = () =>
    run(async () => {
      await apiRequest(`/api/v1/clients/${clientId}/accounts/`, { method: "POST", body: { code } });
      setCode("");
      setPreview(null);
      await queryClient.invalidateQueries({ queryKey: accountsKey });
    });

  const disconnect = (account: Account) => {
    if (!window.confirm(t("clients.accounts.disconnectConfirm", { name: account.name || account.email }))) return;
    void run(async () => {
      await apiRequest(`/api/v1/clients/${clientId}/accounts/${account.id}/`, { method: "DELETE" });
      await queryClient.invalidateQueries({ queryKey: accountsKey });
    });
  };

  const accounts = accountsQuery.data ?? [];

  return (
    <div className="client-accounts">
      <strong className="field-label">{t("clients.accounts.title")}</strong>
      {accountsQuery.isSuccess && accounts.length === 0 && (
        <p className="subtle small-note">{t("clients.accounts.none")}</p>
      )}
      {accounts.map((account) => (
        <p className="client-account-row" key={account.id}>
          <UserCheck size={14} aria-hidden="true" /> {account.name || account.email}{" "}
          <small className="subtle">{account.email}</small>
          <button className="small-button" disabled={busy} onClick={() => disconnect(account)} type="button">
            {t("clients.accounts.disconnect")}
          </button>
        </p>
      ))}

      <form className="client-account-form" onSubmit={check}>
        <label className="field-label" htmlFor={`connect-code-${clientId}`}>
          <KeyRound size={13} aria-hidden="true" /> {t("clients.accounts.codeLabel")}
        </label>
        <div className="row-actions">
          <input
            autoComplete="off"
            className="text-input connect-code-input"
            id={`connect-code-${clientId}`}
            maxLength={12}
            onChange={(event) => {
              setCode(event.target.value);
              setPreview(null);
            }}
            placeholder="K7QM-4XPD"
            value={code}
          />
          <button className="small-button" disabled={busy || code.trim().length < 8} type="submit">
            {t("clients.accounts.check")}
          </button>
        </div>
        <p className="subtle small-note">{t("clients.accounts.hint")}</p>
      </form>

      {preview && (
        <div className="service-notice" role="status">
          <p>{t("clients.accounts.preview", { name: preview.name, email: preview.email })}</p>
          {preview.already_connected ? (
            <p className="subtle small-note">{t("clients.accounts.already")}</p>
          ) : (
            <span className="row-actions">
              <button className="small-button primary" disabled={busy} onClick={() => void connect()} type="button">
                {t("clients.accounts.connect")}
              </button>
              <button className="small-button" onClick={() => setPreview(null)} type="button">
                {t("clients.accounts.cancel")}
              </button>
            </span>
          )}
        </div>
      )}
      {error && <p className="field-error">{error}</p>}
    </div>
  );
}
