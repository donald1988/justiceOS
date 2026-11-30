"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { setRequestLanguage } from "@/lib/api-client";

import { CATALOGS, DEFAULT_LANGUAGE, isUiLanguage, type MessageKey, type UiLanguage } from "./messages";

export { UI_LANGUAGES, isUiLanguage, type MessageKey, type UiLanguage } from "./messages";

const STORAGE_KEY = "justiceos.language";
const RTL_LANGUAGES = new Set(["ar", "he", "fa", "ur"]);

type Translate = (key: MessageKey, vars?: Record<string, string | number>) => string;

type I18nContextValue = {
  language: UiLanguage;
  setLanguage: (language: UiLanguage) => void;
  t: Translate;
  /** Label for an API enum value (`enum.<group>.<value>`); falls back to the raw value. */
  tEnum: (group: string, value: string | null | undefined) => string;
  /** Localized display name for an ISO 3166 country code. */
  countryName: (code: string) => string;
  /** Localized display name for a BCP 47 language code. */
  languageName: (code: string) => string;
};

const I18nContext = createContext<I18nContextValue | null>(null);

function readStoredLanguage(): UiLanguage | null {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    return isUiLanguage(stored) ? stored : null;
  } catch {
    return null;
  }
}

function detectBrowserLanguage(): UiLanguage | null {
  if (typeof navigator === "undefined") return null;
  for (const tag of navigator.languages ?? [navigator.language]) {
    const primary = tag?.split("-")[0]?.toLowerCase();
    if (isUiLanguage(primary)) return primary;
  }
  return null;
}

function makeDisplayNames(language: string, type: "region" | "language") {
  try {
    return new Intl.DisplayNames([language], { type });
  } catch {
    return null;
  }
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  // Always start in the default language so server and first client render match; the
  // effect below then switches to the stored/browser choice.
  const [language, setLanguageState] = useState<UiLanguage>(DEFAULT_LANGUAGE);

  useEffect(() => {
    const initial = readStoredLanguage() ?? detectBrowserLanguage();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- one-time hydration from storage
    if (initial) setLanguageState(initial);
  }, []);

  const queryClient = useQueryClient();
  const appliedLanguage = useRef<UiLanguage | null>(null);
  useEffect(() => {
    setRequestLanguage(language);
    document.documentElement.lang = language;
    document.documentElement.dir = RTL_LANGUAGES.has(language) ? "rtl" : "ltr";
    // Reference data (practice areas, service guides, professional types) is localized by the
    // API from Accept-Language; refetch it when the language actually changes.
    if (appliedLanguage.current !== null && appliedLanguage.current !== language) {
      void queryClient.invalidateQueries();
    }
    appliedLanguage.current = language;
  }, [language, queryClient]);

  const setLanguage = useCallback((next: UiLanguage) => {
    setLanguageState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Storage unavailable (private mode): the choice still applies for this session.
    }
  }, []);

  const value = useMemo<I18nContextValue>(() => {
    const catalog = CATALOGS[language];
    const regions = makeDisplayNames(language, "region");
    const languages = makeDisplayNames(language, "language");
    return {
      language,
      setLanguage,
      t: (key, vars) => {
        let message: string = catalog[key] ?? CATALOGS.en[key] ?? key;
        if (vars) {
          for (const [name, replacement] of Object.entries(vars)) {
            message = message.replaceAll(`{${name}}`, String(replacement));
          }
        }
        return message;
      },
      tEnum: (group, value) => {
        if (!value) return "";
        const key = `enum.${group}.${value}` as MessageKey;
        return catalog[key] ?? CATALOGS.en[key] ?? value;
      },
      countryName: (code) => regions?.of(code) ?? code,
      languageName: (code) => {
        const name = languages?.of(code) ?? code;
        return name.charAt(0).toLocaleUpperCase(language) + name.slice(1);
      },
    };
  }, [language, setLanguage]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  const context = useContext(I18nContext);
  if (!context) throw new Error("useI18n must be used inside <I18nProvider>.");
  return context;
}

/** 🇨🇲-style flag from an ISO 3166-1 alpha-2 code (regional indicator symbols). */
export function flagEmoji(countryCode: string): string {
  if (!/^[A-Za-z]{2}$/.test(countryCode)) return "";
  return String.fromCodePoint(
    ...countryCode.toUpperCase().split("").map((char) => 0x1f1e6 + char.charCodeAt(0) - 65)
  );
}

/** The browser's IANA time zone, e.g. "Africa/Douala". */
export function browserTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone ?? "";
  } catch {
    return "";
  }
}
