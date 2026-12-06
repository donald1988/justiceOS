"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { CalendarCheck, Download, MapPin, Phone, Video } from "lucide-react";
import { useState } from "react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { browserTimeZone, useI18n, type MessageKey } from "@/lib/i18n";
import { formatDateTime, formatTime, icsUrl, isoDay } from "@/lib/scheduling";
import { useSearchContext } from "@/lib/search-context";
import type { ConsultationBooking, LocationType, PublicAvailability } from "@/lib/types";

function LocationIcon({ location }: { location: LocationType }) {
  if (location === "PHONE") return <Phone size={15} aria-hidden="true" />;
  if (location === "IN_PERSON") return <MapPin size={15} aria-hidden="true" />;
  return <Video size={15} aria-hidden="true" />;
}

/** Slot picker + meeting-type choice for one directory professional. Renders `fallback`
 *  (the plain request form) when the professional doesn't take online bookings. */
export default function BookingPicker({
  professionalId,
  defaultName,
  fallback,
}: {
  professionalId: string;
  defaultName: string;
  fallback: React.ReactNode;
}) {
  const { t, language } = useI18n();
  const { context } = useSearchContext();
  const timeZone = browserTimeZone();
  const [day, setDay] = useState<string | null>(null);
  const [slot, setSlot] = useState<string | null>(null);
  const [location, setLocation] = useState<LocationType | null>(null);
  const [name, setName] = useState(defaultName);
  const [phone, setPhone] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState<string | null>(null);

  const availabilityQuery = useQuery({
    queryKey: ["availability", professionalId],
    queryFn: () =>
      apiRequest<PublicAvailability>(
        `/api/v1/scheduling/professionals/${professionalId}/availability/?days=31`
      ),
  });

  const book = useMutation({
    mutationFn: (locationType: LocationType) =>
      apiRequest<ConsultationBooking>(`/api/v1/scheduling/professionals/${professionalId}/bookings/`, {
        method: "POST",
        body: {
          start_at: slot,
          location_type: locationType,
          name,
          phone,
          message,
          client_timezone: timeZone,
          // Governing jurisdiction chosen earlier (matching page), if any — never inferred.
          matter_jurisdiction: context.matterJurisdiction,
        },
      }),
    onError: async (mutationError) => {
      setError(
        mutationError instanceof ApiError ? formatApiErrorDetail(mutationError.detail) : t("booking.failed")
      );
      if (mutationError instanceof ApiError && mutationError.status === 409) {
        setSlot(null);
        await availabilityQuery.refetch();
      }
    },
  });

  if (availabilityQuery.isLoading) return <p className="subtle">{t("booking.loading")}</p>;
  const availability = availabilityQuery.data;
  if (!availability?.accepts_online_booking) {
    return (
      <>
        <p className="subtle">{t("booking.unavailable")}</p>
        {fallback}
      </>
    );
  }

  if (book.data) {
    return (
      <div className="booking-confirmed" role="status">
        <CalendarCheck size={20} aria-hidden="true" />
        <div>
          <p>{t("booking.confirmed", { when: formatDateTime(book.data.start_at, language) })}</p>
          <p className="subtle">{book.data.location_detail}</p>
          <a className="small-button" href={icsUrl(book.data.id)}>
            <Download size={14} aria-hidden="true" /> {t("booking.addToCalendar")}
          </a>
        </div>
      </div>
    );
  }

  // Group slots by the viewer's local day.
  const byDay = new Map<string, string[]>();
  for (const value of availability.slots) {
    const key = isoDay(new Date(value));
    byDay.set(key, [...(byDay.get(key) ?? []), value]);
  }
  const dayKeys = [...byDay.keys()];
  const selectedDay = day && byDay.has(day) ? day : dayKeys[0] ?? null;
  const locations = availability.locations ?? [];
  const chosenLocation = location ?? (locations.length === 1 ? locations[0] : null);
  const needsPhone = chosenLocation === "PHONE";
  const canSubmit = !!slot && !!chosenLocation && !!name.trim() && (!needsPhone || !!phone.trim());

  if (dayKeys.length === 0) return <p className="subtle">{t("booking.noSlots")}</p>;

  return (
    <form
      className="booking-picker"
      onSubmit={(event) => {
        event.preventDefault();
        setError(null);
        if (canSubmit && chosenLocation) book.mutate(chosenLocation);
      }}
    >
      <p className="booking-heading">
        {t("booking.minutes", { minutes: availability.duration_minutes ?? 30 })}
      </p>

      <p className="field-label">{t("booking.pickDay")}</p>
      <div className="day-strip">
        {dayKeys.map((key) => {
          const date = new Date(`${key}T12:00:00`);
          return (
            <button
              aria-pressed={key === selectedDay}
              className={key === selectedDay ? "day-pill selected" : "day-pill"}
              key={key}
              onClick={() => {
                setDay(key);
                setSlot(null);
              }}
              type="button"
            >
              <span>{new Intl.DateTimeFormat(language, { weekday: "short" }).format(date)}</span>
              <b>{date.getDate()}</b>
              <small>{new Intl.DateTimeFormat(language, { month: "short" }).format(date)}</small>
            </button>
          );
        })}
      </div>

      <p className="field-label">{t("booking.pickTime")}</p>
      <div className="slot-grid">
        {(selectedDay ? byDay.get(selectedDay) ?? [] : []).map((value) => (
          <button
            aria-pressed={slot === value}
            className={slot === value ? "chip selected" : "chip"}
            key={value}
            onClick={() => setSlot(value)}
            type="button"
          >
            {formatTime(value, language)}
          </button>
        ))}
      </div>
      <p className="subtle small-note">{t("booking.timesIn", { tz: timeZone.replaceAll("_", " ") })}</p>

      <p className="field-label">{t("booking.how")}</p>
      <div className="location-options">
        {locations.map((value) => (
          <button
            aria-pressed={chosenLocation === value}
            className={chosenLocation === value ? "location-option selected" : "location-option"}
            key={value}
            onClick={() => setLocation(value)}
            type="button"
          >
            <LocationIcon location={value} />
            {t(`location.${value}` as MessageKey)}
          </button>
        ))}
      </div>

      <input
        aria-label={t("booking.name")}
        className="text-input"
        onChange={(event) => setName(event.target.value)}
        placeholder={t("booking.name")}
        required
        value={name}
      />
      <input
        aria-label={needsPhone ? t("booking.phone") : t("booking.phoneOptional")}
        className="text-input"
        onChange={(event) => setPhone(event.target.value)}
        placeholder={needsPhone ? t("booking.phone") : t("booking.phoneOptional")}
        required={needsPhone}
        type="tel"
        value={phone}
      />
      <textarea
        aria-label={t("booking.message")}
        className="text-input"
        onChange={(event) => setMessage(event.target.value)}
        placeholder={t("booking.message")}
        rows={3}
        value={message}
      />
      {error && <p className="field-error">{error}</p>}
      <button className="small-button primary" disabled={!canSubmit || book.isPending} type="submit">
        {book.isPending ? t("booking.confirming") : t("booking.confirm")}
      </button>
    </form>
  );
}
