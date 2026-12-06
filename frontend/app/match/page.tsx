"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { BadgeCheck, CheckCircle2, Info, Scale, Sparkles } from "lucide-react";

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
  results: {
    rank: number;
    score: number;
    reasons: Reason[];
    ai_explanation: string;
    professional: PublicProfessional;
  }[];
};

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
  const sessionQuery = useSession();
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
  const [matter, setMatter] = useState(context.matterJurisdiction);
  const [description, setDescription] = useState("");
  const [language, setLanguage] = useState("");
  const [consultation, setConsultation] = useState("");
  const [parties, setParties] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<MatchResponse | null>(null);

  // A single national jurisdiction (e.g. Cameroon) needs no choice; otherwise ask explicitly.
  const onlyOption = jurisdictions.length === 1 ? jurisdictions[0].code : "";
  const matterCode = jurisdictions.some((j) => j.code === matter) ? matter : onlyOption;

  if (!sessionQuery.isSuccess) {
    return (
      <>
        <p className="eyebrow">{t("match.eyebrow")}</p>
        <h1 className="page-title">{t("match.title")}</h1>
        <p className="subtle">{t("match.signIn")}</p>
        <Link className="new-button" href="/login">
          {t("match.signInButton")}
        </Link>
      </>
    );
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      setResult(
        await apiRequest<MatchResponse>("/api/v1/professionals/match/", {
          method: "POST",
          body: {
            country: context.country,
            matter_jurisdiction: matterCode,
            city_id: context.city || null,
            practice_area: context.practiceArea,
            description,
            language,
            consultation,
            other_parties: parties.split("\n").map((line) => line.trim()).filter(Boolean).slice(0, 10),
          },
        })
      );
    } catch (submitError) {
      setError(submitError instanceof ApiError ? formatApiErrorDetail(submitError.detail) : t("match.failed"));
    } finally {
      setBusy(false);
    }
  }

  const areaName = (code: string | null) =>
    areasQuery.data?.find((area) => area.code === code)?.display_name ?? code ?? "";
  const reasonText = (reason: Reason) => {
    const { code, ...params } = reason;
    const key = `match.reason.${code}` as MessageKey;
    const text = t(key, code === "speaks_language" ? { ...params, language: languageName(String(params.language)) } : params);
    return text === key ? code : text;
  };

  return (
    <>
      <p className="eyebrow">{t("match.eyebrow")}</p>
      <h1 className="page-title">{t("match.title")}</h1>
      <p className="subtle">{t("match.lead")}</p>

      <form className="match-form" onSubmit={submit}>
        <LocationPicker />
        <label className="field-label" htmlFor="matter-jurisdiction">
          <Scale size={14} aria-hidden="true" /> {t("match.matterJurisdiction")}
        </label>
        <select
          className="text-input"
          disabled={!context.country}
          id="matter-jurisdiction"
          onChange={(event) => {
            setMatter(event.target.value);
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
        <p className="subtle small-note">{t("match.matterHint")}</p>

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

        <label className="field-label" htmlFor="match-description">{t("match.description")}</label>
        <textarea className="text-input" id="match-description" maxLength={2000} onChange={(event) => setDescription(event.target.value)} rows={4} value={description} />
        <p className="subtle small-note">{t("match.descriptionHint")}</p>

        <div className="field-row">
          <span>
            <label className="field-label" htmlFor="match-language">{t("match.language")}</label>
            <select className="text-input" id="match-language" onChange={(event) => setLanguage(event.target.value)} value={language}>
              <option value="">{t("match.anyLanguage")}</option>
              {languagesQuery.data?.map((item) => (
                <option key={item.code} value={item.code}>{languageName(item.code)}</option>
              ))}
            </select>
          </span>
          <span>
            <label className="field-label" htmlFor="match-consultation">{t("firm.consultation")}</label>
            <select className="text-input" id="match-consultation" onChange={(event) => setConsultation(event.target.value)} value={consultation}>
              <option value="">{t("firm.consultationAny")}</option>
              <option value="in_person">{t("firm.consultationInPerson")}</option>
              <option value="virtual">{t("firm.consultationVirtual")}</option>
            </select>
          </span>
        </div>

        <label className="field-label" htmlFor="match-parties">{t("match.parties")}</label>
        <textarea className="text-input" id="match-parties" onChange={(event) => setParties(event.target.value)} rows={2} value={parties} />
        <p className="subtle small-note">{t("match.partiesHint")}</p>

        <p className="service-notice" role="note">{t("match.notice")}</p>
        {error && <p className="field-error">{error}</p>}
        <button className="new-button" disabled={busy || !context.country || !matterCode} type="submit">
          {busy ? t("match.searching") : t("match.submit")}
        </button>
      </form>

      {result && (
        <section className="match-results" aria-live="polite">
          <h2>{result.results.length === 1 ? t("match.resultOne") : t("match.results", { count: result.results.length })}</h2>
          <p className="subtle">
            {t("match.considered", { count: result.candidates_considered })}
            {result.practice_area_was_suggested && ` ${t("match.suggestedArea", { area: areaName(result.practice_area) })}`}
          </p>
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
          {result.results.length === 0 && <p className="empty-state">{t("match.none")}</p>}
          <div className="feature-grid">
            {result.results.map((row) => {
              const pro = row.professional;
              const name = pro.professional_name || pro.organization_name;
              return (
                <article className="feature-card match-card" key={pro.id}>
                  <div className="directory-card-head">
                    <div>
                      <h3>#{row.rank} {name}</h3>
                      {pro.professional_name && <p className="subtle directory-firm">{pro.organization_name}</p>}
                    </div>
                    {pro.is_verified && <BadgeCheck className="verified-icon" size={18} aria-label={t("svc.verified")} />}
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
                  <Link
                    className="small-button primary"
                    href={`/directory?${new URLSearchParams({ country: context.country, q: name })}`}
                  >
                    {t("match.contact")}
                  </Link>
                </article>
              );
            })}
          </div>
        </section>
      )}
      {!country && <p className="subtle small-note">{t("svc.globalNote")}</p>}
    </>
  );
}
