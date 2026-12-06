import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";

import { apiRequest } from "./api-client";
import { isUiLanguage, useI18n } from "./i18n";
import type { Country, Language, PracticeArea, UserProfile } from "./types";

const ONE_HOUR = 60 * 60 * 1000;

export function useCountries() {
  return useQuery({
    queryKey: ["reference", "countries"],
    queryFn: () => apiRequest<Country[]>("/api/v1/jurisdictions/countries/"),
    staleTime: ONE_HOUR,
  });
}

export function useLanguages() {
  return useQuery({
    queryKey: ["reference", "languages"],
    queryFn: () => apiRequest<Language[]>("/api/v1/jurisdictions/languages/"),
    staleTime: ONE_HOUR,
  });
}

/** Signed-in users: the profile's language is the source of truth for the interface. */
export function useProfileLanguageSync(profile: UserProfile | undefined) {
  const { language, setLanguage } = useI18n();
  useEffect(() => {
    if (profile && isUiLanguage(profile.language) && profile.language !== language) {
      setLanguage(profile.language);
    }
    // Only react to the profile changing, not to local switches.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile?.language]);
}

/** Practice areas as offered and named in a country ("" = global taxonomy, generic names).
 * The language is part of the key: names are localized by the API (Accept-Language). */
export function usePracticeAreas(country: string) {
  const { language } = useI18n();
  return useQuery({
    queryKey: ["public-practice-areas", country, language],
    queryFn: () =>
      apiRequest<PracticeArea[]>(
        `/api/v1/professionals/practice-areas/${country ? `?country=${country}` : ""}`
      ),
    staleTime: ONE_HOUR,
  });
}
