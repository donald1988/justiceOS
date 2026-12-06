"use client";

import { useDeferredValue, useEffect, useId, useState } from "react";
import { MapPin, X } from "lucide-react";

import { flagEmoji, useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n";
import { useCity, useCitySearch, useCountry, useDivisions } from "@/lib/geo";
import { useCountries } from "@/lib/reference";
import { useSearchContext } from "@/lib/search-context";
import type { City } from "@/lib/types";

/** Accessible city autocomplete (WAI-ARIA combobox pattern). Value is a City id. */
export function CityCombobox({
  country,
  division = "",
  value,
  onChange,
  label,
  id: givenId,
}: {
  country: string;
  division?: string;
  value: string;
  onChange: (city: City | null) => void;
  label?: string;
  id?: string;
}) {
  const { t } = useI18n();
  const autoId = useId();
  const id = givenId ?? `city-${autoId}`;
  const listId = `${id}-list`;
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const query = useDeferredValue(text.trim());
  const selected = useCity(value);
  // A remembered city that no longer exists (or belongs elsewhere) is dropped, not kept as an
  // invisible filter that empties every search.
  const staleCity = Boolean(value) && selected.isError;
  useEffect(() => {
    if (staleCity) onChange(null);
  }, [staleCity, onChange]);
  const results = useCitySearch(country, division, query, open);
  const options = results.data ?? [];
  const shown = open ? text : (selected.data?.name ?? "");

  function choose(city: City | null) {
    onChange(city);
    setText("");
    setOpen(false);
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setOpen(true);
      setActive((index) => Math.min(index + 1, Math.max(options.length - 1, 0)));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((index) => Math.max(index - 1, 0));
    } else if (event.key === "Enter" && open && options[active]) {
      event.preventDefault();
      choose(options[active]);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  }

  return (
    <div className="combobox">
      <label className="field-label" htmlFor={id}>
        {label ?? t("loc.city")}
      </label>
      <div className="combobox-field">
        <MapPin className="input-icon" size={15} aria-hidden="true" />
        <input
          aria-activedescendant={open && options[active] ? `${listId}-${active}` : undefined}
          aria-autocomplete="list"
          aria-controls={listId}
          aria-expanded={open}
          autoComplete="off"
          className="text-input has-icon"
          disabled={!country}
          id={id}
          onBlur={() => window.setTimeout(() => setOpen(false), 120)}
          onChange={(event) => {
            setText(event.target.value);
            setOpen(true);
            setActive(0);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
          placeholder={value ? undefined : t("loc.cityPlaceholder")}
          role="combobox"
          value={shown}
        />
        {value && (
          <button aria-label={t("loc.clearCity")} className="combobox-clear" onClick={() => choose(null)} type="button">
            <X size={14} aria-hidden="true" />
          </button>
        )}
      </div>
      {open && country && (
        <ul className="combobox-list" id={listId} role="listbox">
          {results.isSuccess && options.length === 0 && <li className="combobox-empty">{t("loc.noCities")}</li>}
          {options.map((city, index) => (
            <li
              aria-selected={index === active}
              className={index === active ? "active" : undefined}
              id={`${listId}-${index}`}
              key={city.id}
              onMouseDown={(event) => {
                event.preventDefault();
                choose(city);
              }}
              role="option"
            >
              <strong>{city.name}</strong>
              {city.path.length > 0 && <small>{city.path.map((item) => item.name).join(" · ")}</small>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function DivisionSelect({
  country,
  level,
  parent,
  value,
  onChange,
}: {
  country: string;
  level: string;
  parent: string;
  value: string;
  onChange: (id: string) => void;
}) {
  const { t } = useI18n();
  const id = useId();
  const divisions = useDivisions(country, level, parent || undefined);
  // Same for a remembered division that isn't in this country (e.g. left over from a link).
  const staleDivision =
    Boolean(value) &&
    divisions.isSuccess &&
    !divisions.data.some((item) => item.id === value || item.code === value);
  useEffect(() => {
    if (staleDivision) onChange("");
  }, [staleDivision, onChange]);
  // Accept either an id or a legacy code (e.g. ?state=TX) as the current value.
  const current = divisions.data?.find((item) => item.id === value || item.code === value);
  return (
    <span>
      <label className="field-label" htmlFor={id}>
        {t(`loc.label.${level}` as MessageKey)}
      </label>
      <select className="text-input" id={id} onChange={(event) => onChange(event.target.value)} value={current?.id ?? ""}>
        <option value="">{t("loc.any", { level: t(`loc.level.${level}` as MessageKey) })}</option>
        {divisions.data?.map((item) => (
          <option key={item.id} value={item.id}>
            {item.name}
          </option>
        ))}
      </select>
    </span>
  );
}

/**
 * Country → (configured divisions) → city, bound to the shared search context. The levels come
 * from the country's `search_levels` (US: State, FR: Département, CA: Province, CM: none).
 */
export default function LocationPicker({
  showCountry = true,
  countryOnly = false,
}: {
  showCountry?: boolean;
  /** Only the country select (e.g. Legal Services, where location below country is irrelevant). */
  countryOnly?: boolean;
}) {
  const { t, countryName, language } = useI18n();
  const { context, dispatch } = useSearchContext();
  const countriesQuery = useCountries();
  const country = useCountry(context.country);
  const levels = country?.search_levels ?? [];
  const countryId = useId();
  const collator = new Intl.Collator(language);
  const countries = [...(countriesQuery.data ?? [])].sort((a, b) =>
    collator.compare(countryName(a.code), countryName(b.code))
  );
  const division = [...levels].reverse().map((level) => context.divisions[level]).find(Boolean) ?? "";

  return (
    <div className="location-picker">
      {showCountry && (
        <span>
          <label className="field-label" htmlFor={countryId}>
            {t("loc.country")}
          </label>
          <select
            className="text-input"
            id={countryId}
            onChange={(event) => dispatch({ type: "country", country: event.target.value })}
            value={context.country}
          >
            <option value="">{t("loc.allCountries")}</option>
            {countries.map((item) => (
              <option key={item.code} value={item.code}>
                {flagEmoji(item.code)} {countryName(item.code)}
              </option>
            ))}
          </select>
        </span>
      )}
      {context.country &&
        !countryOnly &&
        levels.map((level, index) => (
          <DivisionSelect
            country={context.country}
            key={level}
            level={level}
            onChange={(id) => dispatch({ type: "division", level, id, levels })}
            parent={index > 0 ? (context.divisions[levels[index - 1]] ?? "") : ""}
            value={context.divisions[level] ?? context.divisions.PENDING ?? ""}
          />
        ))}
      {context.country && !countryOnly && (
        <CityCombobox
          country={context.country}
          division={division || context.divisions.PENDING || ""}
          onChange={(city) => dispatch({ type: "city", city: city?.id ?? "" })}
          value={context.city}
        />
      )}
    </div>
  );
}
