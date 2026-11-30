/**
 * Pure state rules for the shared legal-search context (no React, no imports, so it runs under
 * `node --test`). The context is a *search preference*: it never sets the user's residence,
 * never implies anyone's legal authorization, and never changes the interface language.
 */

export type ProfessionalKind = "all" | "professionals" | "firms";

export type SearchContextState = {
  country: string; // ISO-2, "" = all countries
  /** Selected division id per level, e.g. { STATE: "<uuid>" }. */
  divisions: Record<string, string>;
  city: string; // City id
  /** Governing jurisdiction of the legal matter — separate from where to search for lawyers. */
  matterJurisdiction: string;
  practiceArea: string;
  kind: ProfessionalKind;
};

export const EMPTY_CONTEXT: SearchContextState = {
  country: "",
  divisions: {},
  city: "",
  matterJurisdiction: "",
  practiceArea: "",
  kind: "all",
};

export type SearchAction =
  | { type: "country"; country: string }
  | { type: "division"; level: string; id: string; levels: string[] }
  | { type: "city"; city: string }
  | { type: "matterJurisdiction"; jurisdiction: string }
  | { type: "practiceArea"; practiceArea: string }
  | { type: "kind"; kind: ProfessionalKind }
  | { type: "hydrate"; state: Partial<SearchContextState> }
  | { type: "reset" };

export function reduceSearchContext(state: SearchContextState, action: SearchAction): SearchContextState {
  switch (action.type) {
    case "country": {
      const country = action.country.toUpperCase();
      if (country === state.country) return state;
      // Every geographic and jurisdictional choice belongs to the previous country.
      return { ...state, country, divisions: {}, city: "", matterJurisdiction: "" };
    }
    case "division": {
      const index = action.levels.indexOf(action.level);
      const divisions: Record<string, string> = {};
      // Keep outer levels, set this one, drop deeper levels (they may not be inside it).
      for (const level of action.levels.slice(0, index < 0 ? 0 : index)) {
        if (state.divisions[level]) divisions[level] = state.divisions[level];
      }
      if (action.id) divisions[action.level] = action.id;
      return { ...state, divisions, city: "" };
    }
    case "city":
      return { ...state, city: action.city };
    case "matterJurisdiction":
      return { ...state, matterJurisdiction: action.jurisdiction };
    case "practiceArea":
      return { ...state, practiceArea: action.practiceArea };
    case "kind":
      return { ...state, kind: action.kind };
    case "hydrate":
      return sanitize({ ...state, ...action.state });
    case "reset":
      return EMPTY_CONTEXT;
  }
}

export function sanitize(raw: Partial<SearchContextState> | null | undefined): SearchContextState {
  const value = raw ?? {};
  const divisions: Record<string, string> = {};
  if (value.divisions && typeof value.divisions === "object") {
    for (const [level, id] of Object.entries(value.divisions)) {
      if (/^[A-Z_]{2,16}$/.test(level) && typeof id === "string" && id) divisions[level] = id;
    }
  }
  const kind = value.kind === "professionals" || value.kind === "firms" ? value.kind : "all";
  const text = (input: unknown) => (typeof input === "string" ? input : "");
  return {
    country: /^[A-Za-z]{2}$/.test(text(value.country)) ? text(value.country).toUpperCase() : "",
    divisions,
    city: text(value.city),
    matterJurisdiction: text(value.matterJurisdiction),
    practiceArea: text(value.practiceArea),
    kind,
  };
}

/** The most specific selected division (for API filters), given the country's level order. */
export function deepestDivision(state: SearchContextState, levels: string[]): string {
  for (const level of [...levels].reverse()) {
    if (state.divisions[level]) return state.divisions[level];
  }
  return "";
}

/** Shareable URL form: /directory?country=CM&city=…&division=…&specialization=… */
export function toSearchParams(state: SearchContextState, levels: string[]): URLSearchParams {
  const params = new URLSearchParams();
  if (state.country) params.set("country", state.country);
  const division = deepestDivision(state, levels);
  if (division) params.set("division", division);
  if (state.city) params.set("city", state.city);
  if (state.practiceArea) params.set("specialization", state.practiceArea);
  if (state.kind !== "all") params.set("kind", state.kind);
  return params;
}

/** Reads the URL form back. Division levels are resolved later from the division id. */
export function fromSearchParams(params: URLSearchParams): Partial<SearchContextState> {
  const partial: Partial<SearchContextState> = {};
  const country = params.get("country");
  if (country) partial.country = country;
  const division = params.get("division");
  if (division) partial.divisions = { PENDING: division };
  const city = params.get("city");
  if (city) partial.city = city;
  const area = params.get("specialization") ?? params.get("practice_area");
  if (area) partial.practiceArea = area;
  const kind = params.get("kind");
  if (kind === "professionals" || kind === "firms") partial.kind = kind;
  return partial;
}

/** Best-effort region from the browser ("fr-CM" → "CM"); only a starting suggestion. */
export function regionFromLocale(locale: string | undefined | null): string {
  const match = /^[a-z]{2,3}[-_]([A-Za-z]{2})\b/.exec(locale ?? "");
  return match ? match[1].toUpperCase() : "";
}

/** What the backend's profile.search_preferences expects. */
export function toSavedPreferences(state: SearchContextState) {
  return {
    country: state.country,
    divisions: state.divisions,
    city: state.city,
    practice_area: state.practiceArea,
    kind: state.kind,
  };
}

export function fromSavedPreferences(
  saved: Record<string, unknown> | null | undefined
): Partial<SearchContextState> {
  if (!saved) return {};
  return sanitize({
    country: saved.country as string,
    divisions: saved.divisions as Record<string, string>,
    city: saved.city as string,
    practiceArea: saved.practice_area as string,
    kind: saved.kind as ProfessionalKind,
  });
}
