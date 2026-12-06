"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Ban, Download, Fingerprint, Save, Send } from "lucide-react";

import ContractDocument from "@/components/contract-document";
import { SectionsEditor, ValuesForm } from "@/components/contract-editors";
import SignPanel, { type SignPayload } from "@/components/sign-panel";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import type { ContractDetail, ContractSection } from "@/lib/contracts";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { useSession } from "@/lib/session";

export default function ContractPage() {
  const { contractId } = useParams<{ contractId: string }>();
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const sessionQuery = useSession();
  const key = ["contract", contractId];
  const contractQuery = useQuery({
    queryKey: key,
    queryFn: () => apiRequest<ContractDetail>(`/api/v1/contracts/${contractId}/`),
  });
  const contract = contractQuery.data;

  // Local, editable copy of the draft; saved explicitly.
  const [title, setTitle] = useState("");
  const [sections, setSections] = useState<ContractSection[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expiresInDays, setExpiresInDays] = useState("30");
  const loadedAt = contract?.updated_at;

  useEffect(() => {
    if (!contract || dirty) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- sync the editable copy after each save/load
    setTitle(contract.title);
    setSections(contract.sections);
    setValues(contract.values);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reload only when the server copy changes
  }, [loadedAt]);

  async function run(action: () => Promise<ContractDetail | void>) {
    setError(null);
    setBusy(true);
    try {
      const updated = await action();
      if (updated) queryClient.setQueryData(key, updated);
      await queryClient.invalidateQueries({ queryKey: ["contracts"] });
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("ct.failed"));
    } finally {
      setBusy(false);
    }
  }

  const save = () =>
    run(async () => {
      const updated = await apiRequest<ContractDetail>(`/api/v1/contracts/${contractId}/`, {
        method: "PUT",
        body: { title, sections, values },
      });
      setDirty(false);
      return updated;
    });

  const send = () =>
    run(async () => {
      if (dirty) {
        await apiRequest(`/api/v1/contracts/${contractId}/`, { method: "PUT", body: { title, sections, values } });
        setDirty(false);
      }
      return apiRequest<ContractDetail>(`/api/v1/contracts/${contractId}/send/`, {
        method: "POST",
        body: { expires_in_days: expiresInDays ? Number(expiresInDays) : null },
      });
    });

  const signAsFirm = (payload: SignPayload) =>
    run(() => apiRequest<ContractDetail>(`/api/v1/contracts/${contractId}/sign/`, { method: "POST", body: payload }));

  const voidContract = () => {
    const reason = window.prompt(t("ct.voidPrompt"));
    if (reason === null) return;
    void run(() =>
      apiRequest<ContractDetail>(`/api/v1/contracts/${contractId}/void/`, { method: "POST", body: { reason } })
    );
  };

  if (contractQuery.isLoading) return <p className="empty-state">{t("ct.loading")}</p>;
  if (!contract) return <p className="empty-state">{t("ct.notFound")}</p>;

  const isDraft = contract.status === "DRAFT";
  const me = sessionQuery.data?.user;
  const iMustSign =
    contract.status === "SENT" &&
    contract.signers.some((signer) => signer.is_me && signer.role === "FIRM" && signer.status === "PENDING");
  const fields = [
    ...contract.builtin_variables,
    ...contract.variables.map((variable) => ({ key: variable.key, label: variable.label })),
  ];
  const logoUrl = `/api/v1/contracts/branding/logo/?v=${encodeURIComponent(contract.updated_at)}`;

  return (
    <>
      <section className="welcome-row">
        <div>
          <Link className="secondary-link" href="/contracts">
            <ArrowLeft size={14} aria-hidden="true" /> {t("ct.back")}
          </Link>
          <h1>{contract.title}</h1>
          <p className="subtle">
            {contract.client_name}
            {contract.matter_title && <> · {contract.matter_title}</>}
            {" · "}
            <span className={`status-pill contract-${contract.status.toLowerCase()}`}>
              {t(`ct.status.${contract.status}` as MessageKey)}
            </span>
          </p>
        </div>
        <span className="row-actions">
          <a className="small-button" href={`/api/v1/contracts/${contractId}/pdf/`} rel="noopener" target="_blank">
            <Download size={14} aria-hidden="true" /> {contract.status === "COMPLETED" ? t("ct.downloadSigned") : t("ct.previewPdf")}
          </a>
          {(isDraft || contract.status === "SENT") && (
            <button className="small-button" disabled={busy} onClick={voidContract} type="button">
              <Ban size={14} aria-hidden="true" /> {t("ct.void")}
            </button>
          )}
        </span>
      </section>

      {error && <p className="field-error">{error}</p>}

      <section className="contract-workspace">
        {isDraft ? (
          <div className="panel contract-editor">
            <h2>{t("ct.fillIn")}</h2>
            <ValuesForm
              onChange={(next) => {
                setValues(next);
                setDirty(true);
              }}
              values={values}
              variables={contract.variables}
            />
            <h2>{t("ct.content")}</h2>
            <label className="field-label" htmlFor="ct-edit-title">
              {t("ct.contractTitle")}
            </label>
            <input
              className="text-input"
              id="ct-edit-title"
              onChange={(e) => {
                setTitle(e.target.value);
                setDirty(true);
              }}
              value={title}
            />
            <SectionsEditor
              fields={fields}
              onChange={(next) => {
                setSections(next);
                setDirty(true);
              }}
              sections={sections}
            />
            <div className="contract-editor-actions">
              <button className="small-button" disabled={busy || !dirty} onClick={() => void save()} type="button">
                <Save size={14} aria-hidden="true" /> {dirty ? t("ct.save") : t("ct.saved")}
              </button>
            </div>
            <div className="contract-send">
              {contract.preview.missing.length > 0 && (
                <p className="field-error">{t("ct.missing", { fields: contract.preview.missing.join(", ") })}</p>
              )}
              <label className="field-label" htmlFor="ct-expiry">
                {t("ct.expiresIn")}
              </label>
              <input
                className="text-input"
                id="ct-expiry"
                inputMode="numeric"
                onChange={(e) => setExpiresInDays(e.target.value.replace(/\D/g, ""))}
                value={expiresInDays}
              />
              <button className="new-button" disabled={busy} onClick={() => void send()} type="button">
                <Send size={15} aria-hidden="true" /> {t("ct.send")}
              </button>
              <p className="subtle small-note">{t("ct.sendHint")}</p>
            </div>
          </div>
        ) : (
          <div className="panel contract-editor">
            <h2>{t("ct.signersTitle")}</h2>
            <ul className="contract-signers">
              {contract.signers.map((signer) => (
                <li key={signer.id}>
                  <strong>{signer.name}</strong> — {t(`ct.role.${signer.role}` as MessageKey)} ·{" "}
                  {t(`ct.signer.${signer.status}` as MessageKey)}
                  {signer.signed_at && <> · {new Date(signer.signed_at).toLocaleString()}</>}
                  {signer.decline_reason && <p className="subtle small-note">“{signer.decline_reason}”</p>}
                </li>
              ))}
            </ul>
            {contract.status_reason && <p className="subtle">{contract.status_reason}</p>}
            {iMustSign && (
              <>
                <h2>{t("ct.countersign")}</h2>
                <SignPanel
                  busy={busy}
                  consentText={t("ct.consent")}
                  defaultName={me ? `${me.first_name} ${me.last_name}`.trim() : ""}
                  onSign={(payload) => void signAsFirm(payload)}
                />
              </>
            )}
            <p className="contract-hash">
              <Fingerprint size={13} aria-hidden="true" /> {t("ct.fingerprint")} <code>{contract.content_hash}</code>
            </p>
            {contract.expires_at && contract.status === "SENT" && (
              <p className="subtle small-note">
                {t("ct.expiresOn", { date: new Date(contract.expires_at).toLocaleDateString() })}
              </p>
            )}
            <h2>{t("ct.history")}</h2>
            <ol className="contract-events">
              {contract.events.map((event, index) => (
                <li key={index}>
                  {new Date(event.created_at).toLocaleString()} — {t(`ct.event.${event.kind}` as MessageKey)}
                  {event.actor_name && <> · {event.actor_name}</>}
                </li>
              ))}
            </ol>
          </div>
        )}

        <div className="contract-preview">
          {isDraft && dirty && <p className="subtle small-note">{t("ct.previewStale")}</p>}
          <ContractDocument
            branding={contract.branding}
            firmName={contract.firm_name}
            logoUrl={logoUrl}
            preview={contract.preview}
            signers={contract.signers}
          />
        </div>
      </section>
    </>
  );
}
