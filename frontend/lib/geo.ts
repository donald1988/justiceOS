"use client";

import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "./api-client";
import { useCountries } from "./reference";
import type { City, Country, Division } from "./types";

const ONE_HOUR = 60 * 60 * 1000;

export function useCountry(code: string): Country | undefined {
  const countries = useCountries();
  return code ? countries.data?.find((country) => country.code === code) : undefined;
}

export function useDivisions(country: string, level: string, parent?: string) {
  return useQuery({
    queryKey: ["reference", "divisions", country, level, parent ?? ""],
    queryFn: () => {
      const params = new URLSearchParams({ country, level });
      if (parent) params.set("parent", parent);
      return apiRequest<Division[]>(`/api/v1/jurisdictions/divisions/?${params}`);
    },
    enabled: Boolean(country && level),
    staleTime: ONE_HOUR,
  });
}

/** Server-side autocomplete (max 20 rows) — never downloads a country's whole city list. */
export function useCitySearch(country: string, division: string, query: string, enabled = true) {
  return useQuery({
    queryKey: ["reference", "cities", country, division, query],
    queryFn: () => {
      const params = new URLSearchParams({ country, limit: "12" });
      if (division) params.set("division", division);
      if (query) params.set("q", query);
      return apiRequest<City[]>(`/api/v1/jurisdictions/cities/?${params}`);
    },
    enabled: Boolean(country) && enabled,
    staleTime: 10 * 60 * 1000,
  });
}

export function useCity(id: string) {
  return useQuery({
    queryKey: ["reference", "city", id],
    queryFn: () => apiRequest<City>(`/api/v1/jurisdictions/cities/${id}/`),
    enabled: Boolean(id),
    staleTime: ONE_HOUR,
  });
}
