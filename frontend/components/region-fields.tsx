"use client";

import { Globe, Languages, MapPin } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";

import { apiRequest } from "@/lib/api-client";
import { flagEmoji, UI_LANGUAGES, useI18n, type MessageKey, type UiLanguage } from "@/lib/i18n";
import { useCountries } from "@/lib/reference";
import type { Country, CountryRegion } from "@/lib/types";

const REGION_ORDER: CountryRegion[] = ["AMERICAS", "EUROPE", "AFRICA", "MIDDLE_EAST", "ASIA_PACIFIC"];

/** Compact interface-language picker for auth pages and the app header. When `persist` is
 *  set (signed-in users), the choice is also saved to the user's profile. */
export function LanguageSwitcher({ persist = false }: { persist?: boolean }) {
  const { language, setLanguage, t, languageName } = useI18n();
  const queryClient = useQueryClient();

  async function choose(next: UiLanguage) {
    setLanguage(next);
    if (persist) {
      try {
        await apiRequest("/api/v1/auth/profile/", { method: "PATCH", body: { language: next } });
        await queryClient.invalidateQueries({ queryKey: ["session"] });
      } catch {
        // Interface already switched locally; profile sync can be retried from settings.
      }
    }
  }

  return (
    <label className="language-switcher">
      <Globe size={14} aria-hidden="true" />
      <span className="sr-only">{t("region.languageSwitcher")}</span>
      <select
        aria-label={t("region.languageSwitcher")}
        onChange={(event) => void choose(event.target.value as UiLanguage)}
        value={language}
      >
        {UI_LANGUAGES.map((code) => (
          <option key={code} value={code}>
            {/* Each language in its own name, so a user can always find theirs. */}
            {new Intl.DisplayNames([code], { type: "language" }).of(code)?.replace(/^./, (c) =>
              c.toLocaleUpperCase(code)
            ) ?? languageName(code)}
          </option>
        ))}
      </select>
    </label>
  );
}

export function CountrySelect({
  id,
  value,
  onChange,
  hasIcon = true,
}: {
  id: string;
  value: string;
  onChange: (code: string, country: Country | undefined) => void;
  hasIcon?: boolean;
}) {
  const { t, countryName, language } = useI18n();
  const countriesQuery = useCountries();
  const countries = countriesQuery.data ?? [];
  const collator = new Intl.Collator(language);

  const groups = REGION_ORDER.map((region) => ({
    region,
    countries: countries
      .filter((country) => country.region === region)
      .sort((a, b) => collator.compare(countryName(a.code), countryName(b.code))),
  })).filter((group) => group.countries.length > 0);

  return (
    <div className="input-group">
      {hasIcon && <MapPin className="input-icon" size={16} aria-hidden="true" />}
      <select
        className={hasIcon ? "text-input has-icon" : "text-input"}
        id={id}
        onChange={(event) =>
          onChange(
            event.target.value,
            countries.find((country) => country.code === event.target.value)
          )
        }
        value={value}
      >
        <option value="">{t("region.countryPlaceholder")}</option>
        {groups.map((group) => (
          <optgroup key={group.region} label={t(`region.group.${group.region}` as MessageKey)}>
            {group.countries.map((country) => (
              <option key={country.code} value={country.code}>
                {flagEmoji(country.code)} {countryName(country.code)}
                {country.launch_status !== "AVAILABLE"
                  ? ` · ${t(`region.status.${country.launch_status}` as MessageKey)}`
                  : ""}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </div>
  );
}

/** One-line legal context for the selected country: system, harmonised-law bodies, status. */
export function CountryContext({ country }: { country: Country | undefined }) {
  const { t } = useI18n();
  if (!country) return null;
  const facts = [
    `${t("region.legalSystem")}: ${country.legal_system.display_name}`,
    `${t("region.currency")}: ${country.currency_code}`,
    country.supranational_bodies.length > 0
      ? `${t("region.harmonisedLaw")}: ${country.supranational_bodies.join(", ")}`
      : null,
  ].filter(Boolean);
  return (
    <div className={`country-context status-${country.launch_status.toLowerCase()}`}>
      <p className="country-context-facts">{facts.join(" · ")}</p>
      <p className="country-context-hint">
        {t(`region.hint.${country.launch_status}` as MessageKey)}
      </p>
    </div>
  );
}

/** Interface-language select limited to languages the app ships. */
export function UiLanguageSelect({
  id,
  value,
  onChange,
}: {
  id: string;
  value: string;
  onChange: (code: UiLanguage) => void;
}) {
  const { languageName } = useI18n();
  return (
    <div className="input-group">
      <Languages className="input-icon" size={16} aria-hidden="true" />
      <select
        className="text-input has-icon"
        id={id}
        onChange={(event) => onChange(event.target.value as UiLanguage)}
        value={value}
      >
        {UI_LANGUAGES.map((code) => (
          <option key={code} value={code}>
            {languageName(code)}
          </option>
        ))}
      </select>
    </div>
  );
}

/** Multi-select chips over any catalog language (working/spoken languages). */
export function LanguageChips({
  codes,
  selected,
  onToggle,
}: {
  codes: string[];
  selected: string[];
  onToggle: (code: string) => void;
}) {
  const { languageName } = useI18n();
  return (
    <div className="chip-row">
      {codes.map((code) => (
        <button
          aria-pressed={selected.includes(code)}
          className={selected.includes(code) ? "chip selected" : "chip"}
          key={code}
          onClick={() => onToggle(code)}
          type="button"
        >
          {languageName(code)}
        </button>
      ))}
    </div>
  );
}
