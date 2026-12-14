"use client";

import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { browserTimeZone, useI18n } from "@/lib/i18n";
import { useCountries, useLanguages, useProfileLanguageSync } from "@/lib/reference";
import { signInPathForCurrentPage, staffHome, useSession } from "@/lib/session";
import type { PracticeArea, ProfessionalType } from "@/lib/types";
import {
  CountryContext,
  CountrySelect,
  LanguageChips,
  LanguageSwitcher,
} from "@/components/region-fields";

type AccountType = "INDIVIDUAL" | "LAW_FIRM" | "CLIENT";
type Step = "use" | "firm" | "region" | "practice" | "areas";

function toggle(list: string[], code: string): string[] {
  return list.includes(code) ? list.filter((item) => item !== code) : [...list, code];
}

export default function OnboardingPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t, language, languageName, countryName } = useI18n();
  const sessionQuery = useSession();
  useProfileLanguageSync(sessionQuery.data?.profile);
  const countriesQuery = useCountries();
  const languagesQuery = useLanguages();

  const [step, setStep] = useState<Step>("use");
  const [accountType, setAccountType] = useState<AccountType | null>(null);
  const [firmName, setFirmName] = useState("");
  const [countryCode, setCountryCode] = useState("");
  const [firmLanguage, setFirmLanguage] = useState("");
  const [workingLanguages, setWorkingLanguages] = useState<string[]>([]);
  const [spokenLanguages, setSpokenLanguages] = useState<string[]>([]);
  const [waitlistJoined, setWaitlistJoined] = useState<string | null>(null);
  const [professionalTypeId, setProfessionalTypeId] = useState("");
  const [practiceAreaIds, setPracticeAreaIds] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const platformHome = staffHome(sessionQuery.data?.user.platform_roles);
  useEffect(() => {
    if (sessionQuery.isError) router.replace(signInPathForCurrentPage());
    // The JusticeOS team doesn't open a firm here; send them to the platform admin area.
    else if (platformHome) router.replace(platformHome);
  }, [sessionQuery.isError, platformHome, router]);

  const country = countriesQuery.data?.find((item) => item.code === countryCode);
  const profile = sessionQuery.data?.profile;

  function applyCountryDefaults(code: string) {
    const selected = countriesQuery.data?.find((item) => item.code === code);
    setCountryCode(code);
    setWaitlistJoined(null);
    if (!selected) return;
    setFirmLanguage(selected.default_language);
    setWorkingLanguages(selected.official_languages);
    const personal = profile?.language && selected.official_languages.includes(profile.language)
      ? [profile.language]
      : [selected.default_language];
    setSpokenLanguages(personal);
  }

  // Default the country to the one chosen at registration.
  useEffect(() => {
    if (!countryCode && profile?.country && countriesQuery.data) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- seed from loaded profile
      applyCountryDefaults(profile.country);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile?.country, countriesQuery.data]);

  const professionalTypesQuery = useQuery({
    queryKey: ["professional-types", countryCode, language],
    queryFn: () =>
      apiRequest<ProfessionalType[]>(`/api/v1/professionals/types/?country=${countryCode}`),
    enabled: step === "practice" && !!countryCode,
  });
  const practiceAreasQuery = useQuery({
    queryKey: ["practice-areas", countryCode, language],
    queryFn: () =>
      apiRequest<PracticeArea[]>(
        `/api/v1/professionals/practice-areas/${countryCode ? `?country=${countryCode}` : ""}`
      ),
    enabled: step === "areas",
  });

  const user = sessionQuery.data?.user;
  const fullName = user ? `${user.first_name} ${user.last_name}`.trim() : "";
  const steps: Step[] =
    accountType === "LAW_FIRM"
      ? ["use", "firm", "region", "practice", "areas"]
      : ["use", "region", "practice", "areas"];
  const stepNumber = steps.indexOf(step) + 1;
  const next = () => setStep(steps[steps.indexOf(step) + 1]);
  const back = () => setStep(steps[Math.max(0, steps.indexOf(step) - 1)]);

  // Languages shown as chips: the country's official ones first, then common others.
  const commonLanguages = ["en", "fr", "es", "pt", "ar", "de"];
  const chipLanguages = Array.from(
    new Set([...(country?.official_languages ?? []), ...commonLanguages])
  ).filter((code) => languagesQuery.data?.some((item) => item.code === code) ?? true);

  async function joinWaitlist() {
    if (!country || !user) return;
    setError(null);
    try {
      await apiRequest("/api/v1/jurisdictions/waitlist/", {
        method: "POST",
        body: {
          country: country.code,
          email: user.email,
          organization_name: accountType === "LAW_FIRM" ? firmName : fullName,
          organization_type: accountType ?? "",
          language,
        },
      });
      setWaitlistJoined(country.code);
    } catch (joinError) {
      setError(joinError instanceof ApiError ? String(joinError.detail) : t("onboarding.failed"));
    }
  }

  async function finishOnboarding() {
    setSubmitting(true);
    setError(null);
    try {
      const organizationName =
        accountType === "INDIVIDUAL" ? t("onboarding.legalPractice", { name: fullName }) : firmName;
      const timezone = browserTimeZone();
      await apiRequest("/api/v1/organizations/", {
        method: "POST",
        body: {
          name: organizationName,
          organization_type: accountType,
          country: countryCode,
          default_language: firmLanguage,
          working_languages: accountType === "INDIVIDUAL" ? spokenLanguages : workingLanguages,
          // The browser zone only makes sense when the user is in the country they chose.
          timezone: countryCode === profile?.country ? timezone : "",
        },
      });
      await apiRequest("/api/v1/professionals/me/", {
        method: "POST",
        body: {
          professional_type_id: professionalTypeId,
          preferred_language: language,
          spoken_languages: spokenLanguages,
        },
      });
      if (practiceAreaIds.length > 0) {
        await apiRequest("/api/v1/professionals/me/practice-areas/", {
          method: "PUT",
          body: { practice_area_ids: practiceAreaIds, primary_id: practiceAreaIds[0] },
        });
      }
      await queryClient.invalidateQueries({ queryKey: ["memberships"] });
      router.push("/dashboard");
    } catch (submitError) {
      setError(submitError instanceof ApiError ? String(submitError.detail) : t("onboarding.failed"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-shell">
      <div className="auth-card onboarding-card">
        <div className="auth-topbar">
          <p className="eyebrow">
            {t("onboarding.step", { current: stepNumber, total: steps.length })}
          </p>
          <LanguageSwitcher persist />
        </div>

        {step === "use" && (
          <>
            <h1>{t("onboarding.useTitle")}</h1>
            <div className="onboarding-options">
              <button
                className={accountType === "INDIVIDUAL" ? "onboarding-option selected" : "onboarding-option"}
                onClick={() => setAccountType("INDIVIDUAL")}
                type="button"
              >
                {t("onboarding.individual")}
              </button>
              <button
                className={accountType === "LAW_FIRM" ? "onboarding-option selected" : "onboarding-option"}
                onClick={() => setAccountType("LAW_FIRM")}
                type="button"
              >
                {t("onboarding.firm")}
              </button>
              <button
                className={accountType === "CLIENT" ? "onboarding-option selected" : "onboarding-option"}
                onClick={() => setAccountType("CLIENT")}
                type="button"
              >
                {t("onboarding.client")}
              </button>
            </div>
            {accountType === "CLIENT" && <p className="subtle small-note">{t("onboarding.clientHint")}</p>}
            <button
              className="new-button auth-submit"
              disabled={!accountType}
              // Clients need no firm: their portal shows the code to give their lawyer.
              onClick={accountType === "CLIENT" ? () => router.push("/portal") : next}
              type="button"
            >
              {t("common.continue")}
            </button>
          </>
        )}

        {step === "firm" && (
          <>
            <h1>{t("onboarding.firmTitle")}</h1>
            <label className="field-label" htmlFor="firm-name">
              {t("onboarding.firmName")}
            </label>
            <input
              className="text-input"
              id="firm-name"
              onChange={(event) => setFirmName(event.target.value)}
              value={firmName}
            />
            <div className="onboarding-nav">
              <button className="small-button" onClick={back} type="button">
                {t("common.back")}
              </button>
              <button className="new-button auth-submit" disabled={!firmName} onClick={next} type="button">
                {t("common.continue")}
              </button>
            </div>
          </>
        )}

        {step === "region" && (
          <>
            <h1>{t("onboarding.regionTitle")}</h1>
            <p className="subtle">{t("onboarding.regionSubtitle")}</p>

            <label className="field-label" htmlFor="onboarding-country">
              {t("region.country")}
            </label>
            <CountrySelect id="onboarding-country" onChange={applyCountryDefaults} value={countryCode} />
            <CountryContext country={country} />

            {country && !country.allows_workspaces ? (
              <div className="waitlist-panel">
                <h2>{t("onboarding.waitlistTitle", { country: countryName(country.code) })}</h2>
                {waitlistJoined === country.code ? (
                  <p>{t("onboarding.joinedWaitlist", { country: countryName(country.code) })}</p>
                ) : (
                  <>
                    <p>{t("onboarding.waitlistCopy", { country: countryName(country.code) })}</p>
                    <button className="new-button" onClick={joinWaitlist} type="button">
                      {t("onboarding.joinWaitlist")}
                    </button>
                  </>
                )}
                <p className="subtle">{t("onboarding.chooseAnother")}</p>
              </div>
            ) : (
              country && (
                <>
                  {accountType === "LAW_FIRM" && (
                    <>
                      <label className="field-label" htmlFor="firm-language">
                        {t("onboarding.firmLanguage")}
                      </label>
                      <select
                        className="text-input"
                        id="firm-language"
                        onChange={(event) => {
                          setFirmLanguage(event.target.value);
                          setWorkingLanguages((current) =>
                            current.includes(event.target.value) ? current : [event.target.value, ...current]
                          );
                        }}
                        value={firmLanguage}
                      >
                        {chipLanguages.map((code) => (
                          <option key={code} value={code}>
                            {languageName(code)}
                          </option>
                        ))}
                      </select>

                      <p className="field-label">{t("onboarding.workingLanguages")}</p>
                      <LanguageChips
                        codes={chipLanguages}
                        onToggle={(code) =>
                          code !== firmLanguage && setWorkingLanguages((current) => toggle(current, code))
                        }
                        selected={workingLanguages}
                      />
                    </>
                  )}

                  <p className="field-label">{t("onboarding.spokenLanguages")}</p>
                  <LanguageChips
                    codes={chipLanguages}
                    onToggle={(code) => setSpokenLanguages((current) => toggle(current, code))}
                    selected={spokenLanguages}
                  />
                </>
              )
            )}

            {error && <p className="field-error">{error}</p>}
            <div className="onboarding-nav">
              <button className="small-button" onClick={back} type="button">
                {t("common.back")}
              </button>
              <button
                className="new-button auth-submit"
                disabled={!country?.allows_workspaces || spokenLanguages.length === 0}
                onClick={next}
                type="button"
              >
                {t("common.continue")}
              </button>
            </div>
          </>
        )}

        {step === "practice" && (
          <>
            <h1>{t("onboarding.practiceTitle")}</h1>
            <div className="onboarding-options">
              {professionalTypesQuery.data?.map((type) => (
                <button
                  className={professionalTypeId === type.id ? "onboarding-option selected" : "onboarding-option"}
                  key={type.id}
                  onClick={() => setProfessionalTypeId(type.id)}
                  type="button"
                >
                  {type.display_name}
                  {type.is_country_specific && (
                    <span className="option-badge">{t("onboarding.countrySpecific")}</span>
                  )}
                </button>
              ))}
            </div>
            <div className="onboarding-nav">
              <button className="small-button" onClick={back} type="button">
                {t("common.back")}
              </button>
              <button
                className="new-button auth-submit"
                disabled={!professionalTypeId}
                onClick={next}
                type="button"
              >
                {t("common.continue")}
              </button>
            </div>
          </>
        )}

        {step === "areas" && (
          <>
            <h1>{t("onboarding.areasTitle")}</h1>
            <p className="subtle">{t("onboarding.areasSubtitle")}</p>
            <div className="onboarding-options">
              {practiceAreasQuery.data?.map((area) => (
                <button
                  className={practiceAreaIds.includes(area.id) ? "onboarding-option selected" : "onboarding-option"}
                  key={area.id}
                  onClick={() => setPracticeAreaIds((current) => toggle(current, area.id))}
                  type="button"
                >
                  {area.display_name}
                </button>
              ))}
            </div>
            {error && <p className="field-error">{error}</p>}
            <div className="onboarding-nav">
              <button className="small-button" onClick={back} type="button">
                {t("common.back")}
              </button>
              <button className="new-button auth-submit" disabled={submitting} onClick={finishOnboarding} type="button">
                {submitting ? t("onboarding.finishing") : t("onboarding.finish")}
              </button>
            </div>
          </>
        )}
      </div>
    </main>
  );
}
