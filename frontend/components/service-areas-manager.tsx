"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Globe2, Plus, Trash2 } from "lucide-react";

import { CityCombobox } from "@/components/location-picker";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useCountry, useDivisions } from "@/lib/geo";
import { flagEmoji, useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n";
import { useCountries } from "@/lib/reference";
import type { ServiceArea } from "@/lib/types";

const QUERY_KEY = ["service-areas"];

/** Where a professional offers services: city, region or whole country, optionally remote.
 * Deliberately separate from offices (where they are) and credentials (where licensed). */
export default function ServiceAreasManager({ defaultCountry }: { defaultCountry: string }) {
  const { t, countryName, language } = useI18n();
  const queryClient = useQueryClient();
  const countriesQuery = useCountries();
  const areasQuery = useQuery({
    queryKey: QUERY_KEY,
    queryFn: () => apiRequest<ServiceArea[]>("/api/v1/professionals/me/service-areas/"),
  });
  const [country, setCountry] = useState(defaultCountry);
  const [division, setDivision] = useState("");
  const [cityId, setCityId] = useState("");
  const [remote, setRemote] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const countryRow = useCountry(country);
  const level = countryRow?.search_levels[0] ?? countryRow?.division_levels.at(-1) ?? "";
  const divisions = useDivisions(country, level);
  const collator = new Intl.Collator(language);
  const countries = [...(countriesQuery.data ?? [])].sort((a, b) => collator.compare(countryName(a.code), countryName(b.code)));

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      await queryClient.invalidateQueries({ queryKey: QUERY_KEY });
      return true;
    } catch (actionError) {
      setError(actionError instanceof ApiError ? formatApiErrorDetail(actionError.detail) : t("area.failed"));
      return false;
    }
  }

  async function add(event: React.FormEvent) {
    event.preventDefault();
    const ok = await run(() =>
      apiRequest("/api/v1/professionals/me/service-areas/", {
        method: "POST",
        body: { country, division_id: division || null, city_id: cityId || null, remote },
      })
    );
    if (ok) {
      setDivision("");
      setCityId("");
      setRemote(false);
    }
  }

  function label(area: ServiceArea) {
    const place = area.city?.name ?? area.division?.name ?? t("area.wholeCountry");
    return `${flagEmoji(area.country)} ${place}${area.city || area.division ? `, ${countryName(area.country)}` : ` — ${countryName(area.country)}`}`;
  }

  return (
    <section className="panel matters-panel" style={{ marginTop: 24 }}>
      <div className="panel-heading">
        <h2><Globe2 size={18} aria-hidden="true" /> {t("area.title")}</h2>
      </div>
      <div className="settings-body">
        <p className="subtle small-note">{t("area.lead")}</p>
        {areasQuery.isSuccess && areasQuery.data.length === 0 && <p className="empty-state">{t("area.empty")}</p>}
        <ul className="office-list">
          {areasQuery.data?.map((area) => (
            <li className="office-card" key={area.id}>
              <strong>
                {label(area)}
                {area.remote && <span className="inquiry-status">{t("area.remote")}</span>}
              </strong>
              <button
                aria-label={t("area.remove")}
                className="small-button"
                onClick={() => void run(() => apiRequest(`/api/v1/professionals/me/service-areas/${area.id}/`, { method: "DELETE" }))}
                type="button"
              >
                <Trash2 size={13} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
        <form className="office-form" onSubmit={add}>
          <select aria-label={t("loc.country")} className="text-input" onChange={(event) => { setCountry(event.target.value); setDivision(""); setCityId(""); }} value={country}>
            {countries.map((item) => (
              <option key={item.code} value={item.code}>{flagEmoji(item.code)} {countryName(item.code)}</option>
            ))}
          </select>
          {level && (divisions.data?.length ?? 0) > 0 && (
            <select aria-label={t(`loc.label.${level}` as MessageKey)} className="text-input" onChange={(event) => { setDivision(event.target.value); setCityId(""); }} value={division}>
              <option value="">{t("area.wholeCountry")}</option>
              {divisions.data?.map((item) => (
                <option key={item.id} value={item.id}>{item.name}</option>
              ))}
            </select>
          )}
          <CityCombobox country={country} division={division} label={`${t("loc.city")} (${t("common.optional")})`} onChange={(city) => setCityId(city?.id ?? "")} value={cityId} />
          <label className="inline-check"><input checked={remote} onChange={(event) => setRemote(event.target.checked)} type="checkbox" /> {t("area.remote")}</label>
          {error && <p className="field-error">{error}</p>}
          <button className="small-button primary" disabled={!country} type="submit">
            <Plus size={14} aria-hidden="true" /> {t("area.add")}
          </button>
        </form>
      </div>
    </section>
  );
}
