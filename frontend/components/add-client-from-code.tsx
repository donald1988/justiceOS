"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { KeyRound, UserPlus } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

type Preview = {
  name: string;
  email: string;
  existing_client: { id: string; display_name: string } | null;
};

/** Add a client who already has a JusticeOS account: they give the firm the one-time code from
 * their portal; the firm checks whose account it is and creates the client file from it. */
export default function AddClientFromCode() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [code, setCode] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function send(confirm: boolean) {
    setError(null);
    setDone(null);
    setBusy(true);
    try {
      if (!confirm) {
        setPreview(
          await apiRequest<Preview>("/api/v1/clients/from-code/", { method: "POST", body: { code } })
        );
        return;
      }
      const client = await apiRequest<{ display_name: string; created: boolean }>(
        "/api/v1/clients/from-code/",
        { method: "POST", body: { code, confirm: true } }
      );
      setDone(
        client.created
          ? t("clients.fromCode.added", { name: client.display_name })
          : t("clients.fromCode.alreadyClient", { name: client.display_name })
      );
      setCode("");
      setPreview(null);
      await queryClient.invalidateQueries({ queryKey: ["clients"] });
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("clients.accounts.failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel calendar-panel">
      <div className="panel-heading">
        <h2>
          <UserPlus size={16} aria-hidden="true" /> {t("clients.fromCode.title")}
        </h2>
      </div>
      <p className="subtle small-note">{t("clients.fromCode.lead")}</p>
      <form
        className="client-account-form"
        onSubmit={(event) => {
          event.preventDefault();
          void send(false);
        }}
      >
        <label className="field-label" htmlFor="add-client-code">
          <KeyRound size={13} aria-hidden="true" /> {t("clients.accounts.codeLabel")}
        </label>
        <div className="row-actions">
          <input
            autoComplete="off"
            className="text-input connect-code-input"
            id="add-client-code"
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
      </form>

      {preview && (
        <div className="service-notice" role="status">
          <p>{t("clients.accounts.preview", { name: preview.name, email: preview.email })}</p>
          {preview.existing_client ? (
            <p className="subtle small-note">
              {t("clients.fromCode.alreadyClient", { name: preview.existing_client.display_name })}
            </p>
          ) : (
            <span className="row-actions">
              <button className="small-button primary" disabled={busy} onClick={() => void send(true)} type="button">
                {t("clients.fromCode.add")}
              </button>
              <button className="small-button" onClick={() => setPreview(null)} type="button">
                {t("clients.accounts.cancel")}
              </button>
            </span>
          )}
        </div>
      )}
      {done && (
        <p className="service-notice" role="status">
          {done}
        </p>
      )}
      {error && <p className="field-error">{error}</p>}
    </section>
  );
}
