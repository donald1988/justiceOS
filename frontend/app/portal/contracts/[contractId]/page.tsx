"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, Download, Fingerprint, XCircle } from "lucide-react";

import ContractDocument from "@/components/contract-document";
import SignPanel, { type SignPayload } from "@/components/sign-panel";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import type { PortalContract } from "@/lib/contracts";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { useSession } from "@/lib/session";

export default function PortalContractPage() {
  const { contractId } = useParams<{ contractId: string }>();
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const sessionQuery = useSession();
  const key = ["portal-contract", contractId];
  const contractQuery = useQuery({
    queryKey: key,
    queryFn: () => apiRequest<PortalContract>(`/api/v1/client-portal/contracts/${contractId}/`),
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState("");

  async function act(action: "sign" | "decline", body: object) {
    setError(null);
    setBusy(true);
    try {
      await apiRequest(`/api/v1/client-portal/contracts/${contractId}/${action}/`, { method: "POST", body });
      await queryClient.invalidateQueries({ queryKey: key });
      await queryClient.invalidateQueries({ queryKey: ["portal-contracts"] });
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("ct.failed"));
    } finally {
      setBusy(false);
    }
  }

  const contract = contractQuery.data;
  if (contractQuery.isLoading) return <p className="empty-state">{t("ct.loading")}</p>;
  if (!contract) return <p className="empty-state">{t("ct.notFound")}</p>;

  const user = sessionQuery.data?.user;
  const canSign = contract.status === "SENT" && contract.my_status === "PENDING";

  return (
    <>
      <section className="welcome-row">
        <div>
          <Link className="secondary-link" href="/portal">
            <ArrowLeft size={14} aria-hidden="true" /> {t("portal.home")}
          </Link>
          <h1>{contract.title}</h1>
          <p className="subtle">
            {contract.firm_name} ·{" "}
            <span className={`status-pill contract-${contract.status.toLowerCase()}`}>
              {t(`ct.status.${contract.status}` as MessageKey)}
            </span>
          </p>
        </div>
        <a className="small-button" href={`/api/v1/client-portal/contracts/${contractId}/pdf/`} rel="noopener" target="_blank">
          <Download size={14} aria-hidden="true" /> {contract.status === "COMPLETED" ? t("ct.downloadSigned") : t("ct.downloadPdf")}
        </a>
      </section>

      <section className="contract-workspace portal-contract">
        <div className="contract-preview">
          <ContractDocument
            branding={contract.branding}
            firmName={contract.firm_name}
            logoUrl={`/api/v1/client-portal/contracts/${contractId}/logo/`}
            preview={contract.preview}
            signers={contract.signers}
          />
        </div>

        <div className="panel contract-editor">
          {canSign ? (
            <>
              <h2>{t("ct.portal.signTitle")}</h2>
              <p className="subtle">{t("ct.portal.signLead")}</p>
              <SignPanel
                busy={busy}
                consentText={contract.consent_text ?? t("ct.consent")}
                defaultName={user ? `${user.first_name} ${user.last_name}`.trim() : ""}
                onSign={(payload: SignPayload) => void act("sign", payload)}
              />
              {!declining ? (
                <button className="small-button" onClick={() => setDeclining(true)} type="button">
                  <XCircle size={14} aria-hidden="true" /> {t("ct.portal.decline")}
                </button>
              ) : (
                <div className="decline-box">
                  <label className="field-label" htmlFor="decline-reason">
                    {t("ct.portal.declineReason")} <small>({t("common.optional")})</small>
                  </label>
                  <textarea className="text-input" id="decline-reason" maxLength={500} onChange={(e) => setReason(e.target.value)} rows={3} value={reason} />
                  <span className="row-actions">
                    <button className="small-button" disabled={busy} onClick={() => void act("decline", { reason })} type="button">
                      {t("ct.portal.confirmDecline")}
                    </button>
                    <button className="small-button" onClick={() => setDeclining(false)} type="button">
                      {t("clients.accounts.cancel")}
                    </button>
                  </span>
                </div>
              )}
            </>
          ) : (
            <p className="service-notice" role="status">
              <CheckCircle2 size={15} aria-hidden="true" />{" "}
              {contract.my_status === "SIGNED"
                ? contract.status === "COMPLETED"
                  ? t("ct.portal.allSigned")
                  : t("ct.portal.youSigned")
                : t(`ct.status.${contract.status}` as MessageKey)}
            </p>
          )}
          {error && <p className="field-error">{error}</p>}
          <p className="contract-hash">
            <Fingerprint size={13} aria-hidden="true" /> {t("ct.fingerprint")} <code>{contract.content_hash}</code>
          </p>
          <p className="subtle small-note">{t("ct.portal.fingerprintHint")}</p>
        </div>
      </section>
    </>
  );
}
