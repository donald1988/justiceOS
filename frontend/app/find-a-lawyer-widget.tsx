"use client";

import { useRouter } from "next/navigation";
import { useId } from "react";
import { Search } from "lucide-react";

import LocationPicker from "@/components/location-picker";
import { useCountry } from "@/lib/geo";
import { useI18n } from "@/lib/i18n";
import { usePracticeAreas } from "@/lib/reference";
import { useSearchContext } from "@/lib/search-context";
import { toSearchParams } from "@/lib/search-context-logic";

/** The home page's anonymous "find legal help" search: country → location → legal service.
 * It edits the shared search context, then opens the directory with the same filters. */
export default function FindALawyerWidget() {
  const router = useRouter();
  const { t } = useI18n();
  const { context, dispatch } = useSearchContext();
  const country = useCountry(context.country);
  const areasQuery = usePracticeAreas(context.country);
  const areaId = useId();

  function handleSearch(event: React.FormEvent) {
    event.preventDefault();
    const search = toSearchParams(context, country?.search_levels ?? []).toString();
    router.push(`/directory${search ? `?${search}` : ""}`);
  }

  return (
    <form className="home-search find-card" onSubmit={handleSearch}>
      <div className="find-card-head">
        <span className="find-card-icon">
          <Search size={16} aria-hidden="true" />
        </span>
        <strong>{t("widget.cardTitle")}</strong>
      </div>
      <LocationPicker />
      <span>
        <label className="field-label" htmlFor={areaId}>
          {t("widget.specialization")}
        </label>
        <select
          className="text-input"
          id={areaId}
          onChange={(event) => dispatch({ type: "practiceArea", practiceArea: event.target.value })}
          value={context.practiceArea}
        >
          <option value="">{t("widget.anySpecialization")}</option>
          {areasQuery.data?.map((area) => (
            <option key={area.id} value={area.code}>
              {area.display_name}
            </option>
          ))}
        </select>
      </span>
      <button className="new-button find-card-submit" type="submit">
        <Search size={16} aria-hidden="true" /> {t("widget.submit")}
      </button>
    </form>
  );
}
