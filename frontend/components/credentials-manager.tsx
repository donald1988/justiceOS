"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Plus, Trash2 } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { CredentialType, ProfessionalCredential } from "@/lib/types";

const CREDENTIAL_TYPES: CredentialType[] = [
  "BAR_ADMISSION",
  "PRACTICE_LICENSE",
  "NOTARY_COMMISSION",
  "CERTIFICATION",
  "OTHER",
];

const QUERY_KEY = ["professional-credentials"];

export default function CredentialsManager() {
  const queryClient = useQueryClient();
  const { t, tEnum } = useI18n();
  const credentialsQuery = useQuery({
    queryKey: QUERY_KEY,
    queryFn: () => apiRequest<ProfessionalCredential[]>("/api/v1/professionals/me/credentials/"),
  });
  const [credentialType, setCredentialType] = useState<CredentialType>("BAR_ADMISSION");
  const [jurisdictionLabel, setJurisdictionLabel] = useState("");
  const [issuingAuthority, setIssuingAuthority] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  async function run(action: () => Promise<unknown>, fallback: string) {
    setError(null);
    setIsBusy(true);
    try {
      await action();
      await queryClient.invalidateQueries({ queryKey: QUERY_KEY });
      return true;
    } catch (actionError) {
      setError(actionError instanceof ApiError ? formatApiErrorDetail(actionError.detail) : fallback);
      return false;
    } finally {
      setIsBusy(false);
    }
  }

  async function handleAdd(event: React.FormEvent) {
    event.preventDefault();
    const ok = await run(
      () =>
        apiRequest("/api/v1/professionals/me/credentials/", {
          method: "POST",
          body: {
            credential_type: credentialType,
            jurisdiction_label: jurisdictionLabel,
            issuing_authority: issuingAuthority,
            identifier,
            expires_at: expiresAt || null,
          },
        }),
      t("cred.addFailed")
    );
    if (ok) {
      setJurisdictionLabel("");
      setIssuingAuthority("");
      setIdentifier("");
      setExpiresAt("");
    }
  }

  return (
    <section className="panel matters-panel" style={{ marginTop: 24 }}>
      <div className="panel-heading">
        <h2>{t("cred.title")}</h2>
      </div>
      <div className="settings-body">
        <p className="subtle">{t("cred.lead")}</p>

        <div style={{ marginTop: 12 }}>
          {credentialsQuery.data?.length === 0 && (
            <p className="empty-state">{t("cred.empty")}</p>
          )}
          {credentialsQuery.data?.map((credential) => (
            <div className="credential-row" key={credential.id}>
              <div>
                <strong>
                  {tEnum("credType", credential.credential_type)}{" "}
                  — {credential.jurisdiction_label}
                </strong>
                <small>
                  {[
                    credential.issuing_authority,
                    credential.identifier && t("cred.number", { number: credential.identifier }),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                  {credential.expires_at &&
                    ` · ${t("cred.expires", { date: credential.expires_at })}`}
                </small>
                {credential.status === "REJECTED" && credential.review_note && (
                  <small>{t("cred.reviewerNote", { note: credential.review_note })}</small>
                )}
              </div>
              <span className={`credential-status ${credential.status.toLowerCase()}`}>
                {credential.status === "VERIFIED" && <BadgeCheck size={11} aria-hidden="true" />}{" "}
                {tEnum("credStatus", credential.status)}
              </span>
              <button
                aria-label={t("cred.remove")}
                className="small-button"
                disabled={isBusy}
                onClick={() =>
                  run(
                    () =>
                      apiRequest(`/api/v1/professionals/me/credentials/${credential.id}/`, {
                        method: "DELETE",
                      }),
                    t("cred.removeFailed")
                  )
                }
                type="button"
              >
                <Trash2 size={14} aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>

        <form className="credential-form" onSubmit={handleAdd}>
          <select
            aria-label={t("cred.type")}
            className="text-input"
            onChange={(event) => setCredentialType(event.target.value as CredentialType)}
            value={credentialType}
          >
            {CREDENTIAL_TYPES.map((type) => (
              <option key={type} value={type}>
                {tEnum("credType", type)}
              </option>
            ))}
          </select>
          <input
            aria-label={t("cred.where")}
            className="text-input"
            onChange={(event) => setJurisdictionLabel(event.target.value)}
            placeholder={t("cred.wherePlaceholder")}
            required
            value={jurisdictionLabel}
          />
          <input
            aria-label={t("cred.authority")}
            className="text-input"
            onChange={(event) => setIssuingAuthority(event.target.value)}
            placeholder={t("cred.authorityPlaceholder")}
            value={issuingAuthority}
          />
          <input
            aria-label={t("cred.registration")}
            className="text-input"
            onChange={(event) => setIdentifier(event.target.value)}
            placeholder={t("cred.registration")}
            required
            value={identifier}
          />
          <input
            aria-label={t("cred.expiry")}
            className="text-input"
            onChange={(event) => setExpiresAt(event.target.value)}
            title={t("cred.expiry")}
            type="date"
            value={expiresAt}
          />
          <button className="small-button primary" disabled={isBusy} type="submit">
            <Plus size={14} aria-hidden="true" /> {t("cred.submit")}
          </button>
        </form>
        {error && <p className="field-error">{error}</p>}
      </div>
    </section>
  );
}
