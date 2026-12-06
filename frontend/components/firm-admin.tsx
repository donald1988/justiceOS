"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, MapPin, Plus, Star, Trash2 } from "lucide-react";

import { CityCombobox } from "@/components/location-picker";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { Office } from "@/lib/types";

type FirmProfile = { public_description: string; website: string; can_manage: boolean };

export function useFirmOffices() {
  return useQuery({
    queryKey: ["firm-offices"],
    queryFn: () => apiRequest<Office[]>("/api/v1/professionals/firm/offices/"),
  });
}

function errorText(error: unknown, fallback: string) {
  return error instanceof ApiError ? formatApiErrorDetail(error.detail) : fallback;
}

function ProfileEditor({ profile }: { profile: FirmProfile }) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [description, setDescription] = useState(profile.public_description);
  const [website, setWebsite] = useState(profile.website);
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setState("saving");
    try {
      await apiRequest("/api/v1/professionals/firm/profile/", {
        method: "PATCH",
        body: { public_description: description, website },
      });
      await queryClient.invalidateQueries({ queryKey: ["firm-profile"] });
      setState("saved");
    } catch (saveError) {
      setError(errorText(saveError, t("firmProfile.failed")));
      setState("idle");
    }
  }

  return (
    <form className="simple-form" onSubmit={save} style={{ padding: 0 }}>
      <label className="field-label" htmlFor="firm-description">{t("firmProfile.description")}</label>
      <textarea className="text-input" id="firm-description" maxLength={4000} onChange={(event) => setDescription(event.target.value)} rows={3} value={description} />
      <label className="field-label" htmlFor="firm-website">{t("firmProfile.website")}</label>
      <input className="text-input" id="firm-website" onChange={(event) => setWebsite(event.target.value)} placeholder="https://" type="url" value={website} />
      {error && <p className="field-error">{error}</p>}
      <button className="small-button primary" disabled={state === "saving"} type="submit">
        {state === "saved" ? t("firmProfile.saved") : t("firmProfile.save")}
      </button>
    </form>
  );
}

function OfficeForm({ country, onDone }: { country: string; onDone: () => Promise<void> }) {
  const { t } = useI18n();
  const [cityId, setCityId] = useState("");
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [postal, setPostal] = useState("");
  const [phone, setPhone] = useState("");
  const [inPerson, setInPerson] = useState(true);
  const [isPublic, setIsPublic] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await apiRequest("/api/v1/professionals/firm/offices/", {
        method: "POST",
        body: { city_id: cityId, name, address, postal_code: postal, phone, offers_in_person: inPerson, is_public: isPublic },
      });
      setCityId(""); setName(""); setAddress(""); setPostal(""); setPhone("");
      await onDone();
    } catch (submitError) {
      setError(errorText(submitError, t("office.failed")));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="office-form" onSubmit={submit}>
      <CityCombobox country={country} onChange={(city) => setCityId(city?.id ?? "")} value={cityId} />
      <input aria-label={t("office.name")} className="text-input" onChange={(event) => setName(event.target.value)} placeholder={t("office.name")} value={name} />
      <input aria-label={t("office.address")} className="text-input" onChange={(event) => setAddress(event.target.value)} placeholder={t("office.address")} value={address} />
      <div className="field-row">
        <input aria-label={t("office.postal")} className="text-input" onChange={(event) => setPostal(event.target.value)} placeholder={t("office.postal")} value={postal} />
        <input aria-label={t("office.phone")} className="text-input" onChange={(event) => setPhone(event.target.value)} placeholder={t("office.phone")} type="tel" value={phone} />
      </div>
      <label className="inline-check"><input checked={inPerson} onChange={(event) => setInPerson(event.target.checked)} type="checkbox" /> {t("office.inPerson")}</label>
      <label className="inline-check"><input checked={isPublic} onChange={(event) => setIsPublic(event.target.checked)} type="checkbox" /> {t("office.public")}</label>
      {error && <p className="field-error">{error}</p>}
      <button className="small-button primary" disabled={busy || !cityId} type="submit">
        <Plus size={14} aria-hidden="true" /> {t("office.add")}
      </button>
    </form>
  );
}

/** Settings panel: the firm's public profile and its offices (editable by firm admins). */
export default function FirmAdmin({ country }: { country: string }) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const profileQuery = useQuery({
    queryKey: ["firm-profile"],
    queryFn: () => apiRequest<FirmProfile>("/api/v1/professionals/firm/profile/"),
  });
  const officesQuery = useFirmOffices();
  const [error, setError] = useState<string | null>(null);
  const canManage = profileQuery.data?.can_manage ?? false;

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["firm-offices"] });
  }

  async function act(path: string, method: "PATCH" | "DELETE", body?: unknown) {
    setError(null);
    try {
      await apiRequest(`/api/v1/professionals/firm/offices/${path}`, { method, body });
      await refresh();
    } catch (actionError) {
      setError(errorText(actionError, t("office.failed")));
    }
  }

  return (
    <section className="panel matters-panel" style={{ marginTop: 24 }}>
      <div className="panel-heading">
        <h2><Building2 size={18} aria-hidden="true" /> {t("firmProfile.title")}</h2>
      </div>
      <div className="settings-body">
        {profileQuery.data && canManage && <ProfileEditor key={profileQuery.dataUpdatedAt} profile={profileQuery.data} />}
        {profileQuery.data && !canManage && profileQuery.data.public_description && (
          <p className="subtle">{profileQuery.data.public_description}</p>
        )}

        <h3 className="triage-list-title" style={{ marginTop: 18 }}>{t("office.title")}</h3>
        <p className="subtle small-note">{t("office.lead")}</p>
        {officesQuery.isSuccess && officesQuery.data.length === 0 && <p className="empty-state">{t("office.empty")}</p>}
        <ul className="office-list">
          {officesQuery.data?.map((office) => (
            <li className="office-card" key={office.id}>
              <strong>
                <MapPin size={14} aria-hidden="true" />{" "}
                {office.name || [office.city?.name, office.city?.path.at(-1)?.name].filter(Boolean).join(", ")}
                {office.is_primary && <span className="inquiry-status">{t("office.primary")}</span>}
                {office.is_public === false && <span className="inquiry-status declined">{t("office.private")}</span>}
              </strong>
              <span className="subtle">{[office.address, office.postal_code, office.city?.name].filter(Boolean).join(", ")}</span>
              {canManage && (
                <span className="inquiry-actions">
                  {!office.is_primary && (
                    <button className="small-button" onClick={() => void act(`${office.id}/`, "PATCH", { is_primary: true })} type="button">
                      <Star size={13} aria-hidden="true" /> {t("office.makePrimary")}
                    </button>
                  )}
                  <button aria-label={t("office.remove")} className="small-button" onClick={() => void act(`${office.id}/`, "DELETE")} type="button">
                    <Trash2 size={13} aria-hidden="true" />
                  </button>
                </span>
              )}
            </li>
          ))}
        </ul>
        {error && <p className="field-error">{error}</p>}
        {canManage ? <OfficeForm country={country} onDone={refresh} /> : <p className="subtle small-note">{t("office.adminOnly")}</p>}
      </div>
    </section>
  );
}
