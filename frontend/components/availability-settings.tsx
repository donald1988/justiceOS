"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Plus, Save, Trash2 } from "lucide-react";
import { useState } from "react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { LOCATION_TYPES, weekdayName } from "@/lib/scheduling";
import type { AvailabilityWindow, LocationType, SchedulingProfile } from "@/lib/types";

const NUMBER_FIELDS: { key: keyof SchedulingProfile; label: MessageKey; min: number; max: number; step: number }[] = [
  { key: "consultation_minutes", label: "avail.duration", min: 15, max: 240, step: 15 },
  { key: "buffer_minutes", label: "avail.buffer", min: 0, max: 120, step: 5 },
  { key: "minimum_notice_hours", label: "avail.notice", min: 0, max: 336, step: 1 },
  { key: "booking_window_days", label: "avail.window", min: 1, max: 180, step: 1 },
  { key: "daily_booking_limit", label: "avail.dailyLimit", min: 1, max: 24, step: 1 },
  { key: "slot_step_minutes", label: "avail.step", min: 5, max: 120, step: 5 },
];

const LINK_FIELDS: { key: "zoom_link" | "teams_link" | "google_meet_link"; label: MessageKey; location: LocationType }[] = [
  { key: "zoom_link", label: "avail.zoomLink", location: "ZOOM" },
  { key: "teams_link", label: "avail.teamsLink", location: "TEAMS" },
  { key: "google_meet_link", label: "avail.meetLink", location: "GOOGLE_MEET" },
];

function timeZones(current: string): string[] {
  const supported =
    typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [current];
  return supported.includes(current) ? supported : [current, ...supported];
}

function AvailabilityForm({ initial }: { initial: SchedulingProfile }) {
  const { t, language } = useI18n();
  const [draft, setDraft] = useState<SchedulingProfile>(initial);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const save = useMutation({
    mutationFn: () =>
      apiRequest<SchedulingProfile>("/api/v1/scheduling/profile/", {
        method: "PUT",
        body: {
          ...draft,
          windows: draft.windows.map((window) => ({
            ...window,
            start_time: window.start_time.slice(0, 5),
            end_time: window.end_time.slice(0, 5),
          })),
        },
      }),
    onSuccess: (saved) => {
      setDraft(saved);
      setMessage({ ok: true, text: t("avail.saved") });
    },
    onError: (error) =>
      setMessage({
        ok: false,
        text: error instanceof ApiError ? formatApiErrorDetail(error.detail) : t("avail.failed"),
      }),
  });

  function update<K extends keyof SchedulingProfile>(key: K, value: SchedulingProfile[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
    setMessage(null);
  }

  function updateWindow(index: number, patch: Partial<AvailabilityWindow>) {
    update(
      "windows",
      draft.windows.map((window, position) => (position === index ? { ...window, ...patch } : window))
    );
  }

  function toggleLocation(location: LocationType) {
    const next = draft.offered_locations.includes(location)
      ? draft.offered_locations.filter((item) => item !== location)
      : [...draft.offered_locations, location];
    if (next.length > 0) update("offered_locations", next);
  }

  const windows = draft.windows
    .map((window, index) => ({ window, index }))
    .sort((a, b) => a.window.weekday - b.window.weekday || a.window.start_time.localeCompare(b.window.start_time));

  return (
    <form
      className="availability-layout"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <section className="panel">
        <div className="settings-body">
          <label className="toggle-row">
            <input
              checked={draft.accepts_online_booking}
              onChange={(event) => update("accepts_online_booking", event.target.checked)}
              type="checkbox"
            />
            <span>
              <strong>{t("avail.accept")}</strong>
              <small>{t("avail.acceptHint")}</small>
            </span>
          </label>

          <label className="field-label" htmlFor="avail-tz">
            {t("avail.timezone")}
          </label>
          <select className="text-input" id="avail-tz" onChange={(event) => update("timezone", event.target.value)} value={draft.timezone}>
            {timeZones(draft.timezone).map((zone) => (
              <option key={zone} value={zone}>
                {zone.replaceAll("_", " ")}
              </option>
            ))}
          </select>

          <div className="number-grid">
            {NUMBER_FIELDS.map((field) => (
              <label key={field.key}>
                <span className="field-label">{t(field.label)}</span>
                <input
                  className="text-input"
                  max={field.max}
                  min={field.min}
                  onChange={(event) => update(field.key, Number(event.target.value) as never)}
                  step={field.step}
                  type="number"
                  value={draft[field.key] as number}
                />
              </label>
            ))}
          </div>

          <p className="field-label">{t("avail.locations")}</p>
          <div className="chip-row">
            {LOCATION_TYPES.map((location) => (
              <button
                aria-pressed={draft.offered_locations.includes(location)}
                className={draft.offered_locations.includes(location) ? "chip selected" : "chip"}
                key={location}
                onClick={() => toggleLocation(location)}
                type="button"
              >
                {t(`location.${location}` as MessageKey)}
              </button>
            ))}
          </div>

          <p className="field-label">{t("avail.links")}</p>
          <p className="subtle small-note">{t("avail.linkHint")}</p>
          {LINK_FIELDS.filter((field) => draft.offered_locations.includes(field.location)).map((field) => (
            <label key={field.key}>
              <span className="field-label">{t(field.label)}</span>
              <input
                className="text-input"
                onChange={(event) => update(field.key, event.target.value)}
                placeholder="https://"
                type="url"
                value={draft[field.key]}
              />
            </label>
          ))}
          {draft.offered_locations.includes("IN_PERSON") && (
            <label>
              <span className="field-label">{t("avail.address")}</span>
              <input className="text-input" onChange={(event) => update("office_address", event.target.value)} value={draft.office_address} />
            </label>
          )}
        </div>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <h2>{t("avail.hours")}</h2>
          <button
            className="small-button"
            onClick={() =>
              update("windows", [
                ...draft.windows,
                { weekday: 0, start_time: "09:00", end_time: "17:00", allow_bookings: true },
              ])
            }
            type="button"
          >
            <Plus size={14} aria-hidden="true" /> {t("avail.addHours")}
          </button>
        </div>
        <div className="settings-body">
          <p className="subtle small-note">{t("avail.hoursHint")}</p>
          {windows.map(({ window, index }) => (
            <div className="window-row" key={index}>
              <select
                aria-label={t("avail.hours")}
                className="text-input"
                onChange={(event) => updateWindow(index, { weekday: Number(event.target.value) })}
                value={window.weekday}
              >
                {Array.from({ length: 7 }, (_, day) => (
                  <option key={day} value={day}>
                    {weekdayName(day, language)}
                  </option>
                ))}
              </select>
              <input
                aria-label={t("schedule.start")}
                className="text-input"
                onChange={(event) => updateWindow(index, { start_time: event.target.value })}
                type="time"
                value={window.start_time.slice(0, 5)}
              />
              <input
                aria-label={t("schedule.end")}
                className="text-input"
                onChange={(event) => updateWindow(index, { end_time: event.target.value })}
                type="time"
                value={window.end_time.slice(0, 5)}
              />
              <label className="inline-check">
                <input
                  checked={window.allow_bookings}
                  onChange={(event) => updateWindow(index, { allow_bookings: event.target.checked })}
                  type="checkbox"
                />
                {t("avail.bookable")}
              </label>
              <button
                aria-label={t("avail.remove")}
                className="icon-button compact"
                onClick={() => update("windows", draft.windows.filter((_, position) => position !== index))}
                type="button"
              >
                <Trash2 size={14} aria-hidden="true" />
              </button>
            </div>
          ))}

          {message && (
            <p className="field-error" style={message.ok ? { color: "var(--green)" } : undefined}>
              {message.text}
            </p>
          )}
          <button className="new-button auth-submit" disabled={save.isPending} type="submit">
            <Save size={16} aria-hidden="true" /> {save.isPending ? t("avail.saving") : t("avail.save")}
          </button>
        </div>
      </section>
    </form>
  );
}

export default function AvailabilitySettings() {
  const profileQuery = useQuery({
    queryKey: ["scheduling-profile"],
    queryFn: () => apiRequest<SchedulingProfile>("/api/v1/scheduling/profile/"),
  });
  if (!profileQuery.data) return null;
  return <AvailabilityForm initial={profileQuery.data} />;
}
