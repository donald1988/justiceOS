"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { apiRequest } from "./api-client";
import { useCountries } from "./reference";
import {
  EMPTY_CONTEXT,
  fromSavedPreferences,
  reduceSearchContext,
  regionFromLocale,
  sanitize,
  toSavedPreferences,
  type SearchAction,
  type SearchContextState,
} from "./search-context-logic";
import { useSession } from "./session";

const STORAGE_KEY = "justiceos.search-context";

type SearchContextValue = {
  context: SearchContextState;
  dispatch: (action: SearchAction) => void;
  /** Explicit "save as my default" for signed-in users (profile.search_preferences). */
  save: () => Promise<void>;
};

const SearchContext = createContext<SearchContextValue | null>(null);

function readSession(): Partial<SearchContextState> | null {
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    return raw ? sanitize(JSON.parse(raw)) : null;
  } catch {
    return null;
  }
}

/**
 * Shared legal-search context (country → divisions → city, practice area, professional kind).
 * Visitors keep it for the browsing session (sessionStorage); signed-in users can save it to
 * their profile. It is a search preference only — never residence, never authorization, and it
 * never changes the interface language.
 */
export function SearchContextProvider({ children }: { children: React.ReactNode }) {
  const [context, rawDispatch] = useReducer(reduceSearchContext, EMPTY_CONTEXT);
  const hydrated = useRef(false);
  // Anything the page sets before hydration (e.g. a shared /directory?country=CM link) wins
  // over stored preferences, so hydration is skipped once the context has been touched.
  const touched = useRef(false);
  const dispatch = useCallback((action: SearchAction) => {
    touched.current = true;
    rawDispatch(action);
  }, []);
  const sessionQuery = useSession();
  const countriesQuery = useCountries();
  const queryClient = useQueryClient();

  // One-time hydration after mount (so server and first client render match):
  // this session's choices → saved profile preferences → browser-locale suggestion.
  useEffect(() => {
    if (hydrated.current || sessionQuery.isLoading || !countriesQuery.data) return;
    hydrated.current = true;
    if (touched.current) return;
    const fromSession = readSession();
    if (fromSession?.country || fromSession?.practiceArea) {
      rawDispatch({ type: "hydrate", state: fromSession });
      return;
    }
    const saved = fromSavedPreferences(sessionQuery.data?.profile?.search_preferences);
    if (saved.country) {
      rawDispatch({ type: "hydrate", state: saved });
      return;
    }
    const suggested = regionFromLocale(typeof navigator !== "undefined" ? navigator.language : "");
    if (suggested && countriesQuery.data.some((country) => country.code === suggested)) {
      rawDispatch({ type: "country", country: suggested });
    }
  }, [sessionQuery.isLoading, sessionQuery.data, countriesQuery.data]);

  useEffect(() => {
    if (!hydrated.current) return;
    try {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(context));
    } catch {
      // Storage unavailable: the context still works for this page view.
    }
  }, [context]);

  const save = useCallback(async () => {
    await apiRequest("/api/v1/auth/profile/", {
      method: "PATCH",
      body: { search_preferences: toSavedPreferences(context) },
    });
    await queryClient.invalidateQueries({ queryKey: ["session"] });
  }, [context, queryClient]);

  const value = useMemo(() => ({ context, dispatch, save }), [context, dispatch, save]);
  return <SearchContext.Provider value={value}>{children}</SearchContext.Provider>;
}

export function useSearchContext(): SearchContextValue {
  const value = useContext(SearchContext);
  if (!value) throw new Error("useSearchContext must be used inside <SearchContextProvider>.");
  return value;
}
