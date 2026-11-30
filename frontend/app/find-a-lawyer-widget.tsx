"use client";

import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";

import LocationPicker from "@/components/location-picker";
import { apiRequest } from "@/lib/api-client";
import { useCountry } from "@/lib/geo";
import { useI18n } from "@/lib/i18n";
import { useSearchContext } from "@/lib/search-context";
import { toSearchParams } from "@/lib/search-context-logic";
import type { PracticeArea } from "@/lib/types";

/** The home page's anonymous "find legal help" search: country → location → legal service.
 * It edits the shared search context, then opens the directory with the same filters. */
export default function FindALawyerWidget() {
  const router = useRouter();
  const { t } = useI18n();
  const { context, dispatch } = useSearchContext();
  const country = useCountry(context.country);
  const areasQuery = useQuery({
    queryKey: ["public-practice-areas"],
    queryFn: () => apiRequest<PracticeArea[]>("/api/v1/professionals/practice-areas/"),
  });

  function handleSearch(event: React.FormEvent) {
    event.preventDefault();
    const search = toSearchParams(context, country?.search_levels ?? []).toString();
    router.push(`/directory${search ? `?${search}` : ""}`);
  }

  return (
    <form className="home-search" onSubmit={handleSearch}>
      <LocationPicker />
      <div className="inline-form">
        <select
          aria-label={t("widget.anySpecialization")}
          className="text-input"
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
        <button className="new-button" type="submit">
          <Search size={16} aria-hidden="true" /> {t("widget.submit")}
        </button>
      </div>
    </form>
  );
}
