"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, CircleAlert, CircleCheck, Clock, ExternalLink } from "lucide-react";

import { ResendVerificationButton } from "@/components/verify-email-banner";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { useCountries } from "@/lib/reference";
import {
  DOCUMENT_TYPES,
  LICENCE_DOCUMENT_KINDS,
  statusTone,
  type Dossier,
  type FirmFiling,
  type Licence,
  type MyVerification,
  type VerificationStep,
} from "@/lib/verification";

const QUERY_KEY = ["my-verification"];

function useSubmit() {
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(path: string, form: FormData) {
    setError(null);
    setDone(false);
    setBusy(true);
    try {
      await apiRequest(path, { method: "POST", body: form, isFormData: true });
      await queryClient.invalidateQueries({ queryKey: QUERY_KEY });
      setDone(true);
      return true;
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("vf.failed"));
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { submit, error, done, busy };
}

/** A lawyer's own verification: where they stand, what is left, and the forms to finish it. */
export default function VerificationPage() {
  const { t } = useI18n();
  const query = useQuery({
    queryKey: QUERY_KEY,
    queryFn: () => apiRequest<MyVerification>("/api/v1/verification/me/"),
  });

  if (query.isError) return <p className="empty-state">{t("vf.failed")}</p>;
  if (!query.data) return <p className="empty-state">{t("vf.loading")}</p>;
  const { profile, firm } = query.data;

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("vf.eyebrow")}</p>
          <h1>{t("vf.title")}</h1>
          <p className="subtle">{t("vf.lead")}</p>
        </div>
      </section>

      <div className="admin-tab vf-page">
        {profile ? (
          <>
            <StatusPanel profile={profile} />
            {profile.flags.length > 0 && <FlagsPanel profile={profile} />}
            <IdentityPanel profile={profile} />
            <LicencesPanel profile={profile} />
          </>
        ) : (
          <p className="empty-state">{t("vf.noProfile")}</p>
        )}
        {firm.is_firm && <FirmPanel canManage={firm.can_manage} latest={firm.latest} status={firm.status} />}
      </div>
    </>
  );
}

function formatDate(value: string | null | undefined) {
  return value ? new Date(value.length === 10 ? `${value}T12:00:00` : value).toLocaleDateString() : "";
}

function StatusPanel({ profile }: { profile: Dossier }) {
  const { t } = useI18n();
  const tone = statusTone(profile.status);
  return (
    <section className={`panel vf-status vf-status-${tone || "neutral"}`}>
      <div className="vf-status-head">
        <BadgeCheck aria-hidden="true" size={28} />
        <div>
          <h2>{t(`vf.status.${profile.status}` as MessageKey)}</h2>
          <p className="subtle">{t(`vf.statusLead.${profile.status}` as MessageKey)}</p>
          {profile.verified_since && profile.status === "VERIFIED" && (
            <p className="small-note subtle">{t("vf.verifiedSince", { date: formatDate(profile.verified_since) })}</p>
          )}
          {profile.grace_until && profile.status === "VERIFIED" && profile.steps.some((s) => s.state !== "done") && (
            <p className="small-note vf-warn">{t("vf.graceUntil", { date: formatDate(profile.grace_until) })}</p>
          )}
        </div>
      </div>
      <ol className="vf-steps">
        {profile.steps.map((step) => (
          <StepRow key={step.key} mfaRequired={profile.mfa_required} step={step} />
        ))}
      </ol>
    </section>
  );
}

function StepRow({ step, mfaRequired }: { step: VerificationStep; mfaRequired: boolean }) {
  const { t } = useI18n();
  const Icon = step.state === "done" ? CircleCheck : step.state === "pending" ? Clock : CircleAlert;
  const reasonKey = `vf.reason.${step.key}.${step.reason}` as MessageKey;
  return (
    <li className={`vf-step ${step.state}`}>
      <Icon aria-hidden="true" size={18} />
      <div className="vf-step-body">
        <strong>{t(`vf.step.${step.key}` as MessageKey)}</strong>
        {step.reason && step.state !== "done" && <span className="subtle small-note">{t(reasonKey)}</span>}
        {step.key === "mfa" && !mfaRequired && <span className="subtle small-note">{t("vf.mfaNotRequired")}</span>}
        {step.key === "licence" && step.state === "done" && step.due && (
          <span className="subtle small-note">{t("vf.nextCheck", { date: formatDate(step.due) })}</span>
        )}
        {step.state !== "done" && step.due && step.key !== "licence" && (
          <span className="small-note vf-warn">{t("vf.due", { date: formatDate(step.due) })}</span>
        )}
        {step.key === "email" && step.state !== "done" && <ResendVerificationButton />}
        {step.key === "mfa" && step.state !== "done" && (
          <Link className="vf-link small-note" href="/account/security">{t("vf.setupMfa")}</Link>
        )}
        {step.key === "licence" && step.state !== "done" && (
          <Link className="vf-link small-note" href="/settings">{t("vf.manageLicences")}</Link>
        )}
      </div>
      <span className={`badge ${step.state === "done" ? "ok" : step.state === "problem" ? "danger" : "warn"}`}>
        {t(`vf.state.${step.state}` as MessageKey)}
      </span>
    </li>
  );
}

function FlagsPanel({ profile }: { profile: Dossier }) {
  const { t } = useI18n();
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>{t("vf.flags.title")}</h2>
      </div>
      <ul className="vf-flags">
        {profile.flags.map((flag) => (
          <li className={flag.severity === "BLOCKING" ? "blocking" : ""} key={flag.id}>
            <CircleAlert aria-hidden="true" size={16} />
            <div>
              <span>{t(`vf.flag.${flag.kind}` as MessageKey)}</span>
              {flag.severity === "BLOCKING" && <span className="subtle small-note">{t("vf.flags.blocking")}</span>}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function IdentityPanel({ profile }: { profile: Dossier }) {
  const { t } = useI18n();
  const identity = profile.identity;
  const canSend = !identity || identity.status === "REJECTED" || identity.status === "EXPIRED";
  const [showForm, setShowForm] = useState(false);

  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>{t("vf.id.title")}</h2>
        {identity && (
          <span className={`badge ${statusTone(identity.status)}`}>
            {t(`vf.id.status.${identity.status}` as MessageKey)}
          </span>
        )}
      </div>
      <p className="subtle small-note">{t("vf.id.lead")}</p>
      {identity && (
        <div className="vf-summary">
          <span>{t("vf.id.sentOn", { date: formatDate(identity.submitted_at) })}</span>
          {identity.document_expires_at && identity.status === "VERIFIED" && (
            <span>{t("vf.id.validUntil", { date: formatDate(identity.document_expires_at) })}</span>
          )}
          {identity.review_note && identity.status === "REJECTED" && (
            <span className="field-error">{t("vf.id.note", { note: identity.review_note })}</span>
          )}
        </div>
      )}
      {canSend && (identity === null || showForm) && <IdentityForm selfieRequired={profile.selfie_required} />}
      {canSend && identity !== null && !showForm && (
        <button className="vf-secondary" onClick={() => setShowForm(true)} type="button">
          {t("vf.id.again")}
        </button>
      )}
    </section>
  );
}

function IdentityForm({ selfieRequired }: { selfieRequired: boolean }) {
  const { t } = useI18n();
  const countries = useCountries();
  const { submit, error, done, busy } = useSubmit();

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    for (const name of ["back", "selfie", "document_expires_at"]) {
      const value = form.get(name);
      if (value === "" || (value instanceof File && value.size === 0)) form.delete(name);
    }
    form.delete("consent");
    await submit("/api/v1/verification/me/identity/", form);
  }

  if (done) return <p className="service-notice">{t("vf.sent")}</p>;
  return (
    <form className="vf-form" onSubmit={(event) => void onSubmit(event)}>
      <div className="vf-grid">
        <label className="field-label">
          {t("vf.id.legalFirst")}
          <input className="text-input" name="legal_first_name" required />
        </label>
        <label className="field-label">
          {t("vf.id.legalLast")}
          <input className="text-input" name="legal_last_name" required />
        </label>
        <label className="field-label">
          {t("vf.id.dob")}
          <input className="text-input" name="date_of_birth" required type="date" />
        </label>
        <label className="field-label">
          {t("vf.id.docType")}
          <select className="text-input" defaultValue="PASSPORT" name="document_type">
            {DOCUMENT_TYPES.map((type) => (
              <option key={type} value={type}>{t(`vf.id.docType.${type}` as MessageKey)}</option>
            ))}
          </select>
        </label>
        <label className="field-label">
          {t("vf.id.country")}
          <select className="text-input" name="issuing_country" required>
            <option value="" />
            {countries.data?.map((country) => (
              <option key={country.code} value={country.code}>{country.english_name}</option>
            ))}
          </select>
        </label>
        <label className="field-label">
          {t("vf.id.number")}
          <input autoComplete="off" className="text-input" name="document_number" required />
        </label>
        <label className="field-label">
          {t("vf.id.expires")}
          <input className="text-input" name="document_expires_at" type="date" />
        </label>
      </div>
      <div className="vf-grid">
        <label className="field-label">
          {t("vf.id.front")}
          <input accept="image/jpeg,image/png,image/webp,application/pdf" className="text-input" name="front" required type="file" />
        </label>
        <label className="field-label">
          {t("vf.id.back")}
          <input accept="image/jpeg,image/png,image/webp,application/pdf" className="text-input" name="back" type="file" />
        </label>
        {selfieRequired && (
          <label className="field-label">
            {t("vf.id.selfie")}
            <input accept="image/jpeg,image/png,image/webp" capture="user" className="text-input" name="selfie" required type="file" />
          </label>
        )}
      </div>
      <p className="subtle small-note">{t("vf.id.fileHint")}</p>
      {selfieRequired && <p className="subtle small-note">{t("vf.id.selfieWhy")}</p>}
      <label className="vf-check">
        <input name="consent" required type="checkbox" />
        <span>{t("vf.id.consent")}</span>
      </label>
      {error && <p className="field-error">{error}</p>}
      <button className="vf-primary" disabled={busy} type="submit">{t("vf.id.submit")}</button>
    </form>
  );
}

function LicencesPanel({ profile }: { profile: Dossier }) {
  const { t } = useI18n();
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>{t("vf.lic.title")}</h2>
        <Link className="vf-link small-note" href="/settings">{t("vf.manageLicences")}</Link>
      </div>
      <p className="subtle small-note">{t("vf.lic.lead")}</p>
      {profile.licences.length === 0 && <p className="empty-state">{t("vf.lic.none")}</p>}
      <div className="vf-licences">
        {profile.licences.map((licence) => (
          <LicenceCard key={licence.id} licence={licence} />
        ))}
      </div>
    </section>
  );
}

function LicenceCard({ licence }: { licence: Licence }) {
  const { t } = useI18n();
  const { submit, error, busy } = useSubmit();
  const [kind, setKind] = useState<string>("ADMISSION_CERTIFICATE");
  const [file, setFile] = useState<File | null>(null);
  const rule = licence.rule;
  const lastCheck = licence.checks[0];

  async function upload() {
    if (!file) return;
    const form = new FormData();
    form.append("kind", kind);
    form.append("file", file);
    if (await submit(`/api/v1/verification/me/credentials/${licence.id}/evidence/`, form)) setFile(null);
  }

  return (
    <article className="vf-licence">
      <header>
        <div>
          <strong>{licence.jurisdiction_label}</strong>
          <span className="subtle small-note">
            {rule?.identifier_label ? `${rule.identifier_label}: ` : ""}
            {licence.identifier}
          </span>
        </div>
        <span className={`badge ${statusTone(licence.status === "SUSPENDED" ? "SUSPENDED" : licence.status)}`}>
          {t(`vf.lic.status.${licence.status}` as MessageKey)}
        </span>
      </header>
      {licence.practicing_status !== "UNKNOWN" && (
        <p className="small-note">{t(`vf.lic.practicing.${licence.practicing_status}` as MessageKey)}</p>
      )}
      {rule?.registry_name && (
        <p className="small-note subtle">
          {t("vf.lic.register", { name: rule.registry_name })}
          {rule.registry_url && (
            <>
              {" · "}
              <a className="vf-link" href={rule.registry_url} rel="noopener noreferrer" target="_blank">
                {t("vf.lic.openRegister")} <ExternalLink aria-hidden="true" size={12} />
              </a>
            </>
          )}
        </p>
      )}
      {lastCheck && licence.status === "VERIFIED" && (
        <p className="small-note subtle">
          {t("vf.lic.lastCheck", { date: formatDate(lastCheck.checked_at), authority: lastCheck.authority })}
          {licence.next_check_due && <> · {t("vf.nextCheck", { date: formatDate(licence.next_check_due) })}</>}
        </p>
      )}
      {licence.review_note && licence.status !== "VERIFIED" && (
        <p className="field-error small-note">{licence.review_note}</p>
      )}
      {rule?.requires_good_standing && licence.status !== "VERIFIED" && (
        <p className="small-note vf-warn">{t("vf.lic.goodStanding")}</p>
      )}
      {licence.files.length > 0 && (
        <p className="small-note subtle">
          {t("vf.lic.docs")}: {licence.files.map((f) => t(`vf.lic.docKind.${f.kind}` as MessageKey)).join(", ")}
        </p>
      )}
      {licence.status !== "VERIFIED" && (
        <div className="vf-upload">
          <label className="field-label">
            {t("vf.lic.docKind")}
            <select className="text-input" onChange={(e) => setKind(e.target.value)} value={kind}>
              {LICENCE_DOCUMENT_KINDS.map((value) => (
                <option key={value} value={value}>{t(`vf.lic.docKind.${value}` as MessageKey)}</option>
              ))}
            </select>
          </label>
          <label className="field-label">
            {t("vf.lic.addDoc")}
            <input
              accept="image/jpeg,image/png,image/webp,application/pdf"
              className="text-input"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              type="file"
            />
          </label>
          <button className="vf-secondary" disabled={!file || busy} onClick={() => void upload()} type="button">
            {t("vf.lic.upload")}
          </button>
        </div>
      )}
      {error && <p className="field-error">{error}</p>}
    </article>
  );
}

function FirmPanel({ canManage, latest, status }: { canManage: boolean; latest: FirmFiling | null; status: string | null }) {
  const { t } = useI18n();
  const countries = useCountries();
  const { submit, error, done, busy } = useSubmit();
  const [showForm, setShowForm] = useState(false);
  const canFile = canManage && (!status || status === "REJECTED");

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    for (const name of ["proof_of_address", "authority_letter"]) {
      const value = form.get(name);
      if (value instanceof File && value.size === 0) form.delete(name);
    }
    form.set("attested", form.get("attested") ? "true" : "false");
    await submit("/api/v1/verification/firm/", form);
  }

  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>{t("vf.firm.title")}</h2>
        <span className={`badge ${statusTone(status)}`}>
          {status ? t(`vf.firm.status.${status}` as MessageKey) : t("vf.firm.none")}
        </span>
      </div>
      <p className="subtle small-note">{t("vf.firm.lead")}</p>
      {!canManage && <p className="subtle small-note">{t("vf.firm.adminOnly")}</p>}
      {latest?.review_note && latest.status === "REJECTED" && (
        <p className="field-error">{t("vf.firm.note", { note: latest.review_note })}</p>
      )}
      {done && <p className="service-notice">{t("vf.sent")}</p>}
      {canFile && !done && latest && !showForm && (
        <button className="vf-secondary" onClick={() => setShowForm(true)} type="button">{t("vf.firm.again")}</button>
      )}
      {canFile && !done && (!latest || showForm) && (
        <form className="vf-form" onSubmit={(event) => void onSubmit(event)}>
          <div className="vf-grid">
            <label className="field-label">
              {t("vf.firm.legalName")}
              <input className="text-input" name="legal_name" required />
            </label>
            <label className="field-label">
              {t("vf.firm.regNumber")}
              <input className="text-input" name="registration_number" required />
            </label>
            <label className="field-label">
              {t("vf.firm.registry")}
              <input className="text-input" name="registry_name" required />
            </label>
            <label className="field-label">
              {t("vf.firm.country")}
              <select className="text-input" name="country" required>
                <option value="" />
                {countries.data?.map((country) => (
                  <option key={country.code} value={country.code}>{country.english_name}</option>
                ))}
              </select>
            </label>
            <label className="field-label">
              {t("vf.firm.repTitle")}
              <input className="text-input" name="representative_title" required />
            </label>
            <label className="field-label">
              {t("vf.firm.website")} <span className="subtle">({t("common.optional")})</span>
              <input className="text-input" name="website" placeholder="https://" type="url" />
            </label>
          </div>
          <label className="field-label">
            {t("vf.firm.address")}
            <textarea className="text-input" name="registered_address" required rows={2} />
          </label>
          <div className="vf-grid">
            <label className="field-label">
              {t("vf.firm.cert")}
              <input accept="image/jpeg,image/png,image/webp,application/pdf" className="text-input" name="registration_certificate" required type="file" />
            </label>
            <label className="field-label">
              {t("vf.firm.proofAddress")}
              <input accept="image/jpeg,image/png,image/webp,application/pdf" className="text-input" name="proof_of_address" type="file" />
            </label>
            <label className="field-label">
              {t("vf.firm.authority")}
              <input accept="image/jpeg,image/png,image/webp,application/pdf" className="text-input" name="authority_letter" type="file" />
            </label>
          </div>
          <label className="vf-check">
            <input name="attested" required type="checkbox" />
            <span>{t("vf.firm.attest")}</span>
          </label>
          {error && <p className="field-error">{error}</p>}
          <button className="vf-primary" disabled={busy} type="submit">{t("vf.firm.submit")}</button>
        </form>
      )}
    </section>
  );
}
