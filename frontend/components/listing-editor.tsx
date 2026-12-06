"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useFirmOffices } from "@/components/firm-admin";
import { CityCombobox } from "@/components/location-picker";
import { useI18n } from "@/lib/i18n";
import type { Jurisdiction, LegalProfessional } from "@/lib/types";

/**
 * The professional's public-listing form. Its local state is seeded once from `professional`;
 * the parent remounts it (via `key`) when a fresh copy is loaded, instead of copying server
 * data into state from an effect.
 */
export default function ListingEditor({
  professional,
  country,
  jurisdictions,
}: {
  professional: LegalProfessional;
  country: string;
  jurisdictions: Jurisdiction[];
}) {
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const [bio, setBio] = useState(professional.bio);
  const [yearsOfExperience, setYearsOfExperience] = useState(
    professional.years_of_experience?.toString() ?? ""
  );
  const [publicLocation, setPublicLocation] = useState(professional.public_location);
  const [isPublicListed, setIsPublicListed] = useState(professional.is_public_listed);
  const [jurisdictionId, setJurisdictionId] = useState(professional.default_jurisdiction?.id ?? "");
  const [cityId, setCityId] = useState(professional.city?.id ?? "");
  const [officeIds, setOfficeIds] = useState<string[]>(professional.offices ?? []);
  const officesQuery = useFirmOffices();
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  async function handleSave() {
    setError(null);
    setIsSaving(true);
    try {
      await apiRequest("/api/v1/professionals/me/", {
        method: "PATCH",
        body: {
          bio,
          years_of_experience: yearsOfExperience ? Number(yearsOfExperience) : null,
          public_location: publicLocation,
          is_public_listed: isPublicListed,
          default_jurisdiction_id: jurisdictionId || null,
          city_id: cityId || null,
          office_ids: officeIds,
        },
      });
      await queryClient.invalidateQueries({ queryKey: ["professional-me"] });
    } catch (saveError) {
      setError(
        saveError instanceof ApiError ? formatApiErrorDetail(saveError.detail) : t("listing.failed")
      );
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <>
      <label className="field-label" htmlFor="bio">
        {t("listing.bio")}
      </label>
      <textarea
        className="text-input"
        id="bio"
        onChange={(event) => setBio(event.target.value)}
        rows={3}
        value={bio}
      />

      <label className="field-label" htmlFor="years">
        {t("listing.years")}
      </label>
      <input
        className="text-input"
        id="years"
        min={0}
        onChange={(event) => setYearsOfExperience(event.target.value)}
        type="number"
        value={yearsOfExperience}
      />

      <label className="field-label" htmlFor="practice-state">
        {t("listing.jurisdiction")}
      </label>
      <select
        className="text-input"
        id="practice-state"
        onChange={(event) => setJurisdictionId(event.target.value)}
        value={jurisdictionId}
      >
        <option value="">{t("listing.notSet")}</option>
        {jurisdictions.map((jurisdiction) => (
          <option key={jurisdiction.id} value={jurisdiction.id}>
            {jurisdiction.display_name}
          </option>
        ))}
      </select>
      <p className="subtle small-note">{t("listing.jurisdictionHint")}</p>

      <CityCombobox
        country={country}
        label={t("listing.city")}
        onChange={(city) => setCityId(city?.id ?? "")}
        value={cityId}
      />

      {(officesQuery.data?.length ?? 0) > 0 && (
        <fieldset className="office-picker">
          <legend className="field-label">{t("office.mine")}</legend>
          {officesQuery.data?.map((office) => (
            <label className="inline-check" key={office.id}>
              <input
                checked={officeIds.includes(office.id)}
                onChange={(event) =>
                  setOfficeIds((current) =>
                    event.target.checked ? [...current, office.id] : current.filter((id) => id !== office.id)
                  )
                }
                type="checkbox"
              />
              {office.name || [office.city?.name, office.city?.path.at(-1)?.name].filter(Boolean).join(", ")}
            </label>
          ))}
        </fieldset>
      )}

      <label className="field-label" htmlFor="public-location">
        {t("listing.location")}
      </label>
      <input
        className="text-input"
        id="public-location"
        onChange={(event) => setPublicLocation(event.target.value)}
        placeholder={t("listing.locationPlaceholder")}
        value={publicLocation}
      />

      <label className="field-label inline-check" htmlFor="public-listed" style={{ marginTop: 12 }}>
        <input
          checked={isPublicListed}
          id="public-listed"
          onChange={(event) => setIsPublicListed(event.target.checked)}
          type="checkbox"
        />
        {t("listing.listMe")}
      </label>

      {error && <p className="field-error">{error}</p>}
      <button
        className="small-button primary"
        disabled={isSaving}
        onClick={handleSave}
        style={{ marginTop: 12 }}
        type="button"
      >
        {isSaving ? t("listing.saving") : t("listing.save")}
      </button>
    </>
  );
}
