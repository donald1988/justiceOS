"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink, ShieldCheck } from "lucide-react";

import { LanguageSwitcher } from "@/components/region-fields";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import {
  PRACTICING_STATUSES,
  statusTone,
  type Dossier,
  type EvidenceFile,
  type FirmFiling,
  type IdentitySummary,
  type LawyerStatus,
  type Licence,
  type StaffQueue,
  type VerificationFlag,
} from "@/lib/verification";

type Tab = "identities" | "licences" | "rechecks" | "firms" | "flags";
const TABS: Tab[] = ["identities", "licences", "rechecks", "firms", "flags"];
const STATUSES: LawyerStatus[] = ["PENDING", "UNDER_REVIEW", "VERIFIED", "SUSPENDED", "REJECTED"];
const API = "/api/v1/verification/staff";

function formatDate(value: string | null | undefined) {
  return value ? new Date(value.length === 10 ? `${value}T12:00:00` : value).toLocaleDateString() : "";
}

function useAction() {
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(path: string, body: unknown) {
    setError(null);
    setBusy(true);
    try {
      await apiRequest(path, { method: "POST", body });
      await queryClient.invalidateQueries({ queryKey: ["vs"] });
      return true;
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("vf.failed"));
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { run, error, busy };
}

/** Platform staff only: the queue of ID checks, licence checks, firm filings and flags. */
export default function StaffVerificationPage() {
  const { t } = useI18n();
  const session = useSession();
  const [profileId, setProfileId] = useState<string | null>(null);

  let body: React.ReactNode;
  if (session.isPending) body = <p className="empty-state">{t("vf.loading")}</p>;
  else if (session.isError)
    body = (
      <p className="empty-state">
        {t("vs.notStaff")}{" "}
        <Link className="vf-link" href={`/login?next=${encodeURIComponent("/staff/verification")}`}>{t("vs.signIn")}</Link>
      </p>
    );
  else if (!session.data.user.is_staff) body = <p className="empty-state">{t("vs.notStaff")}</p>;
  else if (profileId) body = <DossierView onBack={() => setProfileId(null)} profileId={profileId} />;
  else body = <QueueView onOpen={setProfileId} />;

  return (
    <div className="vs-shell">
      <header className="vs-top">
        <ShieldCheck aria-hidden="true" size={20} />
        <strong>{t("vs.title")}</strong>
        <span style={{ marginLeft: "auto" }}>
          <LanguageSwitcher />
        </span>
      </header>
      <main className="vs-main vf-page">{body}</main>
    </div>
  );
}

function QueueView({ onOpen }: { onOpen: (profileId: string) => void }) {
  const { t } = useI18n();
  const [tab, setTab] = useState<Tab>("identities");
  const query = useQuery({ queryKey: ["vs", "queue"], queryFn: () => apiRequest<StaffQueue>(`${API}/queue/`) });
  if (query.isError) return <p className="empty-state">{t("vf.failed")}</p>;
  const queue = query.data;
  if (!queue) return <p className="empty-state">{t("vf.loading")}</p>;

  const sizes: Record<Tab, number> = {
    identities: queue.identities.length,
    licences: queue.licences.length,
    rechecks: queue.rechecks.length,
    firms: queue.firms.length,
    flags: queue.flags.length,
  };

  return (
    <>
      <p className="subtle">{t("vs.lead")}</p>
      <div className="vs-counts">
        {STATUSES.map((status) => (
          <span className={`badge ${statusTone(status)}`} key={status}>
            {t(`vf.status.${status}` as MessageKey)}: {queue.counts[status] ?? 0}
          </span>
        ))}
      </div>
      <nav aria-label={t("vs.title")} className="admin-tabs" role="tablist">
        {TABS.map((key) => (
          <button aria-selected={tab === key} className={tab === key ? "active" : ""} key={key} onClick={() => setTab(key)} role="tab" type="button">
            {t(`vs.tab.${key}` as MessageKey)} ({sizes[key]})
          </button>
        ))}
      </nav>
      <section className="panel">
        {sizes[tab] === 0 && <p className="empty-state">{t("vs.empty")}</p>}
        <div className="admin-table" role="table">
          {tab === "identities" &&
            queue.identities.map((row) => (
              <QueueRow key={row.identity_id} meta={t("vs.sentOn", { date: formatDate(row.submitted_at) })} name={row.name} onOpen={row.profile_ids[0] ? () => onOpen(row.profile_ids[0]) : undefined} />
            ))}
          {(tab === "licences" || tab === "rechecks") &&
            (tab === "licences" ? queue.licences : queue.rechecks).map((row) => (
              <QueueRow
                detail={`${row.jurisdiction_label} · ${row.identifier} · ${row.organization}`}
                key={row.credential_id}
                meta={tab === "rechecks" ? t("vs.dueOn", { date: formatDate(row.next_check_due) }) : t("vs.sentOn", { date: formatDate(row.created_at) })}
                name={row.name}
                onOpen={() => onOpen(row.profile_id)}
              />
            ))}
          {tab === "flags" &&
            queue.flags.map((flag) => (
              <QueueRow
                detail={flag.detail || t(`vf.flag.${flag.kind}` as MessageKey)}
                key={flag.id}
                meta={flag.severity}
                name={flag.name}
                onOpen={flag.profile_ids[0] ? () => onOpen(flag.profile_ids[0]) : undefined}
              />
            ))}
        </div>
        {tab === "firms" && queue.firms.map((firm) => <FirmReview firm={firm} key={firm.id} />)}
      </section>
    </>
  );
}

function QueueRow({ name, detail, meta, onOpen }: { name: string; detail?: string; meta: string; onOpen?: () => void }) {
  const { t } = useI18n();
  return (
    <div className="admin-row" role="row">
      <div className="admin-cell grow" role="cell">
        <strong>{name}</strong>
        {detail && <span className="subtle small-note">{detail}</span>}
      </div>
      <div className="admin-cell small subtle" role="cell">{meta}</div>
      <div className="admin-cell actions" role="cell">
        {onOpen && <button className="vf-secondary" onClick={onOpen} type="button">{t("vs.open")}</button>}
      </div>
    </div>
  );
}

function Files({ files }: { files: EvidenceFile[] }) {
  const { t } = useI18n();
  if (files.length === 0) return null;
  return (
    <div className="vs-files">
      {files.map((file) => (
        <div className="vs-file" key={file.id}>
          <span className="small-note">{t(`vs.file.${file.kind}` as MessageKey)}</span>
          {file.purged ? (
            <span className="subtle small-note">{t("vs.purged")}</span>
          ) : file.content_type.startsWith("image/") ? (
            <a href={`${API}/evidence/${file.id}/`} rel="noopener noreferrer" target="_blank">
              {/* eslint-disable-next-line @next/next/no-img-element -- authenticated, audited, never cached */}
              <img alt={file.kind} src={`${API}/evidence/${file.id}/`} />
            </a>
          ) : (
            <a className="vf-link small-note" href={`${API}/evidence/${file.id}/`} rel="noopener noreferrer" target="_blank">
              {file.filename} <ExternalLink aria-hidden="true" size={12} />
            </a>
          )}
        </div>
      ))}
    </div>
  );
}

function DossierView({ profileId, onBack }: { profileId: string; onBack: () => void }) {
  const { t } = useI18n();
  const query = useQuery({
    queryKey: ["vs", "dossier", profileId],
    queryFn: () => apiRequest<Dossier>(`${API}/lawyers/${profileId}/`),
  });
  if (query.isError) return <p className="empty-state">{t("vf.failed")}</p>;
  const dossier = query.data;
  if (!dossier) return <p className="empty-state">{t("vf.loading")}</p>;

  return (
    <>
      <button className="vf-secondary" onClick={onBack} type="button">
        <ArrowLeft aria-hidden="true" size={14} /> {t("vs.back")}
      </button>
      <section className="welcome-row" style={{ marginTop: 16 }}>
        <div>
          <h1>{dossier.name}</h1>
          <p className="subtle">
            {dossier.email} · {dossier.organization.name}
          </p>
          <span className={`badge ${statusTone(dossier.status)}`}>{t(`vf.status.${dossier.status}` as MessageKey)}</span>
        </div>
      </section>
      <div className="vs-dossier">
        <div className="admin-tab">
          <IdentityReview identity={dossier.identity} />
          {dossier.flags.length > 0 && <FlagList flags={dossier.flags} />}
          {dossier.firm && (
            <section className="panel">
              <div className="panel-heading">
                <h2>{t("vf.firm.title")}</h2>
                <span className={`badge ${statusTone(dossier.firm.status)}`}>{t(`vf.firm.status.${dossier.firm.status}` as MessageKey)}</span>
              </div>
              <p className="small-note">{dossier.firm.legal_name} · {dossier.firm.registration_number}</p>
            </section>
          )}
        </div>
        <div className="admin-tab">
          <section className="panel">
            <div className="panel-heading">
              <h2>{t("vf.lic.title")}</h2>
            </div>
            {dossier.licences.length === 0 && <p className="empty-state">{t("vf.lic.none")}</p>}
            <div className="vf-licences">
              {dossier.licences.map((licence) => (
                <LicenceReview key={licence.id} licence={licence} />
              ))}
            </div>
          </section>
        </div>
      </div>
    </>
  );
}

function IdentityReview({ identity }: { identity: IdentitySummary | null }) {
  const { t } = useI18n();
  const { run, error, busy } = useAction();
  const [authentic, setAuthentic] = useState(false);
  const [nameMatches, setNameMatches] = useState(false);
  const [selfieMatches, setSelfieMatches] = useState(false);
  const [note, setNote] = useState("");

  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>{t("vf.id.title")}</h2>
        {identity && <span className={`badge ${statusTone(identity.status)}`}>{t(`vf.id.status.${identity.status}` as MessageKey)}</span>}
      </div>
      {!identity && <p className="empty-state">{t("vf.reason.identity.not_started")}</p>}
      {identity && (
        <>
          <dl className="vs-kv">
            <dt>{t("vs.legalName")}</dt>
            <dd>{identity.legal_first_name} {identity.legal_last_name}</dd>
            <dt>{t("vs.dob")}</dt>
            <dd>{formatDate(identity.date_of_birth)}</dd>
            <dt>{t("vf.id.docType")}</dt>
            <dd>
              {t("vs.docEnding", {
                type: t(`vf.id.docType.${identity.document_type}` as MessageKey),
                last4: identity.document_number_last4 ?? "",
                country: identity.issuing_country,
              })}
            </dd>
            <dt>{t("vf.id.expires")}</dt>
            <dd>{formatDate(identity.document_expires_at) || "—"}</dd>
          </dl>
          <Files files={identity.files ?? []} />
          {identity.review_note && <p className="small-note subtle">{identity.review_note}</p>}
          {identity.status === "SUBMITTED" && (
            <div className="vf-form">
              <label className="vf-check"><input checked={authentic} onChange={(e) => setAuthentic(e.target.checked)} type="checkbox" /><span>{t("vs.check.authentic")}</span></label>
              <label className="vf-check"><input checked={nameMatches} onChange={(e) => setNameMatches(e.target.checked)} type="checkbox" /><span>{t("vs.check.name")}</span></label>
              {identity.selfie_required && (
                <label className="vf-check"><input checked={selfieMatches} onChange={(e) => setSelfieMatches(e.target.checked)} type="checkbox" /><span>{t("vs.check.selfie")}</span></label>
              )}
              <label className="field-label">
                {t("vs.note")}
                <textarea className="text-input" maxLength={500} onChange={(e) => setNote(e.target.value)} rows={2} value={note} />
              </label>
              {error && <p className="field-error">{error}</p>}
              <div className="vs-actions">
                <button className="vf-primary" disabled={busy} onClick={() => void run(`${API}/identities/${identity.id}/review/`, { approve: true, note, document_authentic: authentic, name_matches: nameMatches, selfie_matches: selfieMatches })} type="button">{t("vs.approve")}</button>
                <button className="vf-danger" disabled={busy} onClick={() => void run(`${API}/identities/${identity.id}/review/`, { approve: false, note })} type="button">{t("vs.reject")}</button>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function LicenceReview({ licence }: { licence: Licence }) {
  const { t } = useI18n();
  const { run, error, busy } = useAction();
  const rule = licence.rule;
  const [method, setMethod] = useState("REGISTRY_SEARCH");
  const [outcome, setOutcome] = useState("CONFIRMED");
  const [practicing, setPracticing] = useState("ACTIVE");
  const [nameMatches, setNameMatches] = useState(false);
  const [authority, setAuthority] = useState(rule?.registry_name || licence.issuing_authority);
  const [source, setSource] = useState(rule?.registry_url ?? "");
  const [restrictions, setRestrictions] = useState("");

  return (
    <article className="vf-licence">
      <header>
        <div>
          <strong>{licence.jurisdiction_label}</strong>
          <span className="subtle small-note">{rule?.identifier_label ? `${rule.identifier_label}: ` : ""}{licence.identifier}</span>
        </div>
        <span className={`badge ${statusTone(licence.status)}`}>{t(`vf.lic.status.${licence.status}` as MessageKey)}</span>
      </header>
      {rule?.registry_name && (
        <p className="small-note subtle">
          {t("vf.lic.register", { name: rule.registry_name })}
          {rule.registry_url && (
            <> · <a className="vf-link" href={rule.registry_url} rel="noopener noreferrer" target="_blank">{t("vf.lic.openRegister")} <ExternalLink aria-hidden="true" size={12} /></a></>
          )}
        </p>
      )}
      {rule?.notes && <p className="small-note subtle">{rule.notes}</p>}
      <Files files={licence.files} />
      <div className="vf-grid">
        <label className="field-label">
          {t("vs.lic.method")}
          <select className="text-input" onChange={(e) => setMethod(e.target.value)} value={method}>
            {["REGISTRY_SEARCH", "ISSUER_CONFIRMATION"].map((value) => (
              <option key={value} value={value}>{t(`vs.lic.method.${value}` as MessageKey)}</option>
            ))}
          </select>
        </label>
        <label className="field-label">
          {t("vs.lic.outcome")}
          <select className="text-input" onChange={(e) => setOutcome(e.target.value)} value={outcome}>
            {["CONFIRMED", "NOT_FOUND", "MISMATCH"].map((value) => (
              <option key={value} value={value}>{t(`vs.lic.outcome.${value}` as MessageKey)}</option>
            ))}
          </select>
        </label>
        <label className="field-label">
          {t("vs.lic.practicing")}
          <select className="text-input" onChange={(e) => setPracticing(e.target.value)} value={practicing}>
            {PRACTICING_STATUSES.map((value) => (
              <option key={value} value={value}>{t(`vf.lic.practicing.${value}` as MessageKey)}</option>
            ))}
          </select>
        </label>
        <label className="field-label">
          {t("vs.lic.authority")}
          <input className="text-input" onChange={(e) => setAuthority(e.target.value)} value={authority} />
        </label>
      </div>
      <label className="field-label">
        {t("vs.lic.source")}
        <input className="text-input" onChange={(e) => setSource(e.target.value)} value={source} />
      </label>
      <label className="field-label">
        {t("vs.lic.restrictions")}
        <textarea className="text-input" onChange={(e) => setRestrictions(e.target.value)} rows={2} value={restrictions} />
      </label>
      <label className="vf-check"><input checked={nameMatches} onChange={(e) => setNameMatches(e.target.checked)} type="checkbox" /><span>{t("vs.lic.nameMatches")}</span></label>
      {error && <p className="field-error">{error}</p>}
      <button
        className="vf-primary"
        disabled={busy}
        onClick={() =>
          void run(`${API}/credentials/${licence.id}/check/`, {
            method,
            outcome,
            practicing_status: practicing,
            name_matches: nameMatches,
            authority,
            source_reference: source,
            disciplinary_notes: restrictions,
          })
        }
        type="button"
      >
        {t("vs.lic.record")}
      </button>
      {licence.checks.length > 0 && (
        <div className="vs-history">
          <strong className="small-note">{t("vs.lic.history")}</strong>
          {licence.checks.map((check) => (
            <div key={check.id}>
              {formatDate(check.checked_at)} · {t(`vs.lic.outcome.${check.outcome}` as MessageKey)} ·{" "}
              {t(`vf.lic.practicing.${check.practicing_status}` as MessageKey)} · {check.authority} · {check.checked_by}
              <br />
              <span className="subtle">{check.source_reference}</span>
              {check.disciplinary_notes && <><br />{check.disciplinary_notes}</>}
            </div>
          ))}
        </div>
      )}
    </article>
  );
}

function FlagList({ flags }: { flags: VerificationFlag[] }) {
  const { t } = useI18n();
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>{t("vf.flags.title")}</h2>
      </div>
      <div className="vs-history">
        {flags.map((flag) => (
          <FlagRow flag={flag} key={flag.id} />
        ))}
      </div>
    </section>
  );
}

function FlagRow({ flag }: { flag: VerificationFlag }) {
  const { t } = useI18n();
  const { run, error, busy } = useAction();
  const [note, setNote] = useState("");
  return (
    <div>
      <span className={`badge ${flag.severity === "BLOCKING" ? "danger" : "warn"}`}>{flag.severity}</span>{" "}
      <strong>{t(`vf.flag.${flag.kind}` as MessageKey)}</strong>
      {flag.detail && <p className="small-note">{flag.detail}</p>}
      {flag.resolved_at ? (
        <p className="small-note subtle">✓ {flag.resolution_note}</p>
      ) : (
        <div className="vf-upload">
          <label className="field-label">
            {t("vs.flag.note")}
            <input className="text-input" onChange={(e) => setNote(e.target.value)} value={note} />
          </label>
          <button className="vf-secondary" disabled={busy || !note.trim()} onClick={() => void run(`${API}/flags/${flag.id}/resolve/`, { note })} type="button">
            {t("vs.flag.resolve")}
          </button>
        </div>
      )}
      {error && <p className="field-error">{error}</p>}
    </div>
  );
}

function FirmReview({ firm }: { firm: FirmFiling }) {
  const { t } = useI18n();
  const { run, error, busy } = useAction();
  const [registration, setRegistration] = useState(false);
  const [address, setAddress] = useState(false);
  const [representative, setRepresentative] = useState(false);
  const [note, setNote] = useState("");
  return (
    <article className="vf-licence" style={{ margin: "12px 0" }}>
      <header>
        <div>
          <strong>{firm.legal_name}</strong>
          <span className="subtle small-note">{firm.organization_name}</span>
        </div>
        <span className={`badge ${statusTone(firm.status)}`}>{t(`vf.firm.status.${firm.status}` as MessageKey)}</span>
      </header>
      <dl className="vs-kv">
        <dt>{t("vf.firm.regNumber")}</dt>
        <dd>{firm.registration_number}</dd>
        <dt>{t("vf.firm.registry")}</dt>
        <dd>{firm.registry_name} ({firm.country})</dd>
        <dt>{t("vf.firm.address")}</dt>
        <dd>{firm.registered_address}</dd>
        {firm.website && (<><dt>{t("vf.firm.website")}</dt><dd>{firm.website}</dd></>)}
      </dl>
      <p className="small-note subtle">
        {t("vs.firm.attested", { name: `${firm.representative_name} <${firm.representative_email ?? ""}>`, title: firm.representative_title, date: formatDate(firm.attested_at) })}
      </p>
      <Files files={firm.files} />
      <label className="vf-check"><input checked={registration} onChange={(e) => setRegistration(e.target.checked)} type="checkbox" /><span>{t("vs.firm.registration")}</span></label>
      <label className="vf-check"><input checked={address} onChange={(e) => setAddress(e.target.checked)} type="checkbox" /><span>{t("vs.firm.address")}</span></label>
      <label className="vf-check"><input checked={representative} onChange={(e) => setRepresentative(e.target.checked)} type="checkbox" /><span>{t("vs.firm.representative")}</span></label>
      <label className="field-label">
        {t("vs.note")}
        <textarea className="text-input" maxLength={500} onChange={(e) => setNote(e.target.value)} rows={2} value={note} />
      </label>
      {error && <p className="field-error">{error}</p>}
      <div className="vs-actions">
        <button className="vf-primary" disabled={busy} onClick={() => void run(`${API}/firms/${firm.id}/review/`, { approve: true, note, registration_confirmed: registration, address_confirmed: address, representative_authorized: representative })} type="button">{t("vs.approve")}</button>
        <button className="vf-danger" disabled={busy} onClick={() => void run(`${API}/firms/${firm.id}/review/`, { approve: false, note })} type="button">{t("vs.reject")}</button>
      </div>
    </article>
  );
}
