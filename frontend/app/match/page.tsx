"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import {
  BadgeCheck,
  Building2,
  CalendarCheck,
  CheckCircle2,
  Info,
  MapPin,
  Scale,
  Sparkles,
  UserRound,
  Video,
} from "lucide-react";

import { saveIntakeDraft } from "@/components/intake-form";
import LocationPicker from "@/components/location-picker";
import { PublicFooter, PublicHeader } from "@/components/public-chrome";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useCountry } from "@/lib/geo";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n";
import { useLanguages, usePracticeAreas } from "@/lib/reference";
import { useSearchContext } from "@/lib/search-context";
import { useSession } from "@/lib/session";
import { useHydrated } from "@/lib/use-hydrated";
import type { Jurisdiction, PublicProfessional } from "@/lib/types";

type Reason = { code: string } & Record<string, string | number>;
type MatchResponse = {
  request_id: string;
  practice_area: string | null;
  practice_area_was_suggested: boolean;
  method: "DETERMINISTIC" | "AI_RERANK";
  candidates_considered: number;
  exclusions: Record<string, number>;
  signed_in: boolean;
  conflict_checked: boolean;
  results: {
    rank: number;
    score: number;
    reasons: Reason[];
    ai_explanation: string;
    professional: PublicProfessional;
  }[];
};
type FormState = { description: string; language: string; consultation: string; parties: string; matter: string };

// Answers survive the trip to the sign-in page (this browser tab only).
const FORM_KEY = "justiceos.match-form";

function readForm(): Partial<FormState> {
  try {
    return JSON.parse(window.sessionStorage.getItem(FORM_KEY) ?? "{}") as Partial<FormState>;
  } catch {
    return {};
  }
}

export default function MatchPage() {
  // Depends on session, saved search context and language: render after hydration only.
  const hydrated = useHydrated();
  return (
    <main className="landing-shell">
      <PublicHeader />
      <section className="landing-section">{hydrated && <MatchContent />}</section>
      <PublicFooter />
    </main>
  );
}

function MatchContent() {
  const { t, languageName } = useI18n();
  const router = useRouter();
  const sessionQuery = useSession();
  const signedIn = sessionQuery.isSuccess;
  const { context, dispatch } = useSearchContext();
  const country = useCountry(context.country);
  const areasQuery = usePracticeAreas(context.country);
  const languagesQuery = useLanguages();
  const jurisdictionsQuery = useQuery({
    queryKey: ["public-jurisdictions", context.country],
    queryFn: () => apiRequest<Jurisdiction[]>(`/api/v1/jurisdictions/?country=${context.country}`),
    enabled: Boolean(context.country),
  });
  const jurisdictions = (jurisdictionsQuery.data ?? []).filter((j) => j.level !== "SUPRANATIONAL");
  const [form, setForm] = useState<FormState>(() => ({
    description: "",
    language: "",
    consultation: "",
    parties: "",
    matter: context.matterJurisdiction,
    ...readForm(),
  }));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<MatchResponse | null>(null);
  const resultsRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    try {
      window.sessionStorage.setItem(FORM_KEY, JSON.stringify(form));
    } catch {
      // Storage unavailable: answers just aren't kept across pages.
    }
  }, [form]);

  // A single national jurisdiction (e.g. Cameroon) needs no choice; otherwise ask explicitly.
  const onlyOption = jurisdictions.length === 1 ? jurisdictions[0].code : "";
  const matterCode = jurisdictions.some((j) => j.code === form.matter) ? form.matter : onlyOption;
  const update = (patch: Partial<FormState>) => setForm((current) => ({ ...current, ...patch }));
  const canSearch = Boolean(context.country && matterCode && (context.practiceArea || form.description.trim()));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const response = await apiRequest<MatchResponse>("/api/v1/professionals/match/", {
        method: "POST",
        body: {
          country: context.country,
          matter_jurisdiction: matterCode,
          city_id: context.city || null,
          practice_area: context.practiceArea,
          description: form.description,
          language: form.language,
          consultation: form.consultation,
          other_parties: signedIn
            ? form.parties.split("\n").map((line) => line.trim()).filter(Boolean).slice(0, 10)
            : [],
        },
      });
      setResult(response);
      window.setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (submitError) {
      setError(
        submitError instanceof ApiError
          ? submitError.status === 429
            ? t("match.tooMany")
            : formatApiErrorDetail(submitError.detail)
          : t("match.failed")
      );
    } finally {
      setBusy(false);
    }
  }

  function requestConsultation(professional: PublicProfessional) {
    // Carry the answers into that lawyer's request form, then open it (after sign-in if needed).
    saveIntakeDraft(professional.id, {
      practiceArea: result?.practice_area ?? context.practiceArea,
      message: form.description,
      matterJurisdiction: matterCode,
      otherParties: form.parties,
    });
    const name = professional.professional_name || professional.organization_name;
    const target = `/directory?${new URLSearchParams({
      country: context.country,
      q: name,
      open: professional.id,
    })}`;
    router.push(signedIn ? target : `/login?next=${encodeURIComponent(target)}`);
  }

  const areaName = (code: string | null) =>
    areasQuery.data?.find((area) => area.code === code)?.display_name ?? code ?? "";
  const reasonText = (reason: Reason) => {
    const { code, ...params } = reason;
    const key = `match.reason.${code}` as MessageKey;
    const text = t(key, code === "speaks_language" ? { ...params, language: languageName(String(params.language)) } : params);
    return text === key ? code : text;
  };
  const returnHere = `/login?next=${encodeURIComponent("/match")}`;

  return (
    <>
      <p className="eyebrow">{t("match.eyebrow")}</p>
      <h1 className="page-title">{t("match.title")}</h1>
      <p className="subtle">{t("match.lead")}</p>
      <ol className="match-steps" aria-label={t("match.howTitle")}>
        <li>
          <b>1</b> {t("match.how1")}
        </li>
        <li>
          <b>2</b> {t("match.how2")}
        </li>
        <li>
          <b>3</b> {t("match.how3")}
        </li>
      </ol>

      <form className="match-form" onSubmit={submit}>
        <fieldset className="match-step">
          <legend>
            <span className="step-number">1</span> {t("match.step.where")}
          </legend>
          <LocationPicker />
        </fieldset>

        <fieldset className="match-step" disabled={!context.country}>
          <legend>
            <span className="step-number">2</span> {t("match.step.law")}
          </legend>
          {jurisdictions.length > 1 ? (
            <>
              <label className="field-label" htmlFor="matter-jurisdiction">
                <Scale size={14} aria-hidden="true" /> {t("match.matterJurisdiction")}
              </label>
              <select
                className="text-input"
                id="matter-jurisdiction"
                onChange={(event) => {
                  update({ matter: event.target.value });
                  dispatch({ type: "matterJurisdiction", jurisdiction: event.target.value });
                }}
                required
                value={matterCode}
              >
                <option value="">{t("match.chooseJurisdiction")}</option>
                {jurisdictions.map((jurisdiction) => (
                  <option key={jurisdiction.id} value={jurisdiction.code}>
                    {jurisdiction.display_name}
                  </option>
                ))}
              </select>
            </>
          ) : (
            <p className="subtle">
              <Scale size={14} aria-hidden="true" />{" "}
              {jurisdictions[0] ? t("match.lawOf", { name: jurisdictions[0].display_name }) : t("match.pickCountryFirst")}
            </p>
          )}
          <p className="subtle small-note">{t("match.matterHint")}</p>
        </fieldset>

        <fieldset className="match-step" disabled={!context.country}>
          <legend>
            <span className="step-number">3</span> {t("match.step.need")}
          </legend>
          <label className="field-label" htmlFor="match-area">{t("match.practiceArea")}</label>
          <select
            className="text-input"
            id="match-area"
            onChange={(event) => dispatch({ type: "practiceArea", practiceArea: event.target.value })}
            value={context.practiceArea}
          >
            <option value="">{t("match.suggestArea")}</option>
            {areasQuery.data?.map((area) => (
              <option key={area.id} value={area.code}>{area.display_name}</option>
            ))}
          </select>
          <label className="field-label" htmlFor="match-description">
            {context.practiceArea ? t("match.description") : t("match.descriptionNeeded")}
          </label>
          <textarea
            className="text-input"
            id="match-description"
            maxLength={2000}
            onChange={(event) => update({ description: event.target.value })}
            placeholder={t("match.descriptionPlaceholder")}
            rows={4}
            value={form.description}
          />
          <p className="subtle small-note">{t("match.descriptionHint")}</p>
        </fieldset>

        <fieldset className="match-step" disabled={!context.country}>
          <legend>
            <span className="step-number">4</span> {t("match.step.prefs")}
          </legend>
          <div className="field-row">
            <span>
              <label className="field-label" htmlFor="match-language">{t("match.language")}</label>
              <select className="text-input" id="match-language" onChange={(event) => update({ language: event.target.value })} value={form.language}>
                <option value="">{t("match.anyLanguage")}</option>
                {languagesQuery.data?.map((item) => (
                  <option key={item.code} value={item.code}>{languageName(item.code)}</option>
                ))}
              </select>
            </span>
            <span>
              <label className="field-label" htmlFor="match-consultation">{t("firm.consultation")}</label>
              <select className="text-input" id="match-consultation" onChange={(event) => update({ consultation: event.target.value })} value={form.consultation}>
                <option value="">{t("firm.consultationAny")}</option>
                <option value="in_person">{t("firm.consultationInPerson")}</option>
                <option value="virtual">{t("firm.consultationVirtual")}</option>
              </select>
            </span>
          </div>
          {signedIn ? (
            <>
              <label className="field-label" htmlFor="match-parties">{t("match.parties")}</label>
              <textarea className="text-input" id="match-parties" onChange={(event) => update({ parties: event.target.value })} rows={2} value={form.parties} />
              <p className="subtle small-note">{t("match.partiesHint")}</p>
            </>
          ) : (
            <p className="subtle small-note">
              <Info size={13} aria-hidden="true" /> {t("match.partiesSignedOut")} <Link href={returnHere}>{t("match.signInButton")}</Link>
            </p>
          )}
        </fieldset>

        <p className="service-notice" role="note">{t("match.notice")}</p>
        {error && <p className="field-error">{error}</p>}
        {!canSearch && context.country && <p className="subtle small-note">{t("match.needMore")}</p>}
        <button className="new-button" disabled={busy || !canSearch} type="submit">
          {busy ? t("match.searching") : t("match.submit")}
        </button>
        {!country && <p className="subtle small-note">{t("svc.globalNote")}</p>}
      </form>

      {result && (
        <section className="match-results" aria-live="polite" ref={resultsRef}>
          <h2>{result.results.length === 1 ? t("match.resultOne") : t("match.results", { count: result.results.length })}</h2>
          <p className="subtle">
            {t("match.considered", { count: result.candidates_considered })}
            {result.practice_area_was_suggested && ` ${t("match.suggestedArea", { area: areaName(result.practice_area) })}`}
          </p>
          {!result.signed_in && result.results.length > 0 && (
            <div className="match-visitor-banner">
              <UserRound size={18} aria-hidden="true" />
              <p>{t("match.visitorBanner")}</p>
              <span className="row-actions">
                <Link className="small-button primary" href={returnHere}>{t("match.signInButton")}</Link>
                <Link className="small-button" href={`/register?next=${encodeURIComponent("/match")}`}>{t("match.createAccount")}</Link>
              </span>
            </div>
          )}
          {Object.keys(result.exclusions).length > 0 && (
            <details className="match-exclusions">
              <summary><Info size={13} aria-hidden="true" /> {t("match.excludedTitle")}</summary>
              <ul>
                {Object.entries(result.exclusions).map(([code, count]) => (
                  <li key={code}>{t(`match.excluded.${code}` as MessageKey, { count })}</li>
                ))}
              </ul>
            </details>
          )}
          {result.results.length === 0 && (
            <div className="empty-state">
              <p>{t("match.none")}</p>
              <p className="subtle small-note">{t("match.noneTips")}</p>
              <Link className="small-button" href={`/directory?country=${context.country}`}>{t("match.browseDirectory")}</Link>
            </div>
          )}
          <div className="feature-grid">
            {result.results.map((row) => {
              const pro = row.professional;
              const name = pro.professional_name || pro.organization_name;
              const licence = pro.verified_credentials?.[0];
              return (
                <article className="feature-card match-card" key={pro.id}>
                  <div className="directory-card-head">
                    <div>
                      <h3>#{row.rank} {name}</h3>
                      {pro.professional_name && (
                        <p className="subtle directory-firm">
                          <Building2 size={13} aria-hidden="true" /> {pro.organization_name}
                        </p>
                      )}
                    </div>
                    {pro.is_verified && <BadgeCheck className="verified-icon" size={18} aria-label={t("svc.verified")} />}
                  </div>
                  <p className="subtle">
                    {pro.display_title || pro.professional_type_name}
                    {licence && ` · ${licence.credential_type_label} ${licence.jurisdiction_label}`}
                  </p>
                  {(pro.city || pro.public_location) && (
                    <p className="subtle">
                      <MapPin size={13} aria-hidden="true" /> {pro.city ? pro.city.name : pro.public_location}
                    </p>
                  )}
                  <div className="match-chips">
                    {pro.accepts_online_booking && (
                      <span className="badge ok"><CalendarCheck size={12} aria-hidden="true" /> {t("match.chip.booking")}</span>
                    )}
                    {pro.offers_virtual && (
                      <span className="badge ok"><Video size={12} aria-hidden="true" /> {t("match.chip.virtual")}</span>
                    )}
                    {pro.spoken_languages?.slice(0, 3).map((code) => (
                      <span className="badge" key={code}>{languageName(code)}</span>
                    ))}
                  </div>
                  <strong className="triage-list-title">{t("match.whyTitle")}</strong>
                  <ul className="match-reasons">
                    {row.reasons.map((reason, index) => (
                      <li className={reason.code === "court_admission_not_verified" ? "caution" : undefined} key={index}>
                        <CheckCircle2 size={13} aria-hidden="true" /> {reasonText(reason)}
                      </li>
                    ))}
                  </ul>
                  {row.ai_explanation && (
                    <p className="match-ai">
                      <Sparkles size={13} aria-hidden="true" /> <small>{t("match.aiLabel")}:</small> {row.ai_explanation}
                    </p>
                  )}
                  <span className="row-actions">
                    <button className="small-button primary" onClick={() => requestConsultation(pro)} type="button">
                      {signedIn ? t("match.request") : t("match.requestSignIn")}
                    </button>
                    {pro.organization_is_firm && (
                      <Link className="small-button" href={`/firms/${pro.organization_id}`}>
                        {t("match.viewFirm")}
                      </Link>
                    )}
                  </span>
                </article>
              );
            })}
          </div>
        </section>
      )}
    </>
  );
}
