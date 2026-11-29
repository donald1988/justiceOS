import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "./api-client";
import type { ConsultationBooking, LocationType, TaskPriority } from "./types";

export const LOCATION_TYPES: LocationType[] = ["ZOOM", "TEAMS", "GOOGLE_MEET", "PHONE", "IN_PERSON"];
export const PRIORITIES: TaskPriority[] = ["URGENT", "HIGH", "MEDIUM", "LOW"];

export function startOfDay(date: Date): Date {
  const copy = new Date(date);
  copy.setHours(0, 0, 0, 0);
  return copy;
}

export function addDays(date: Date, days: number): Date {
  const copy = new Date(date);
  copy.setDate(copy.getDate() + days);
  return copy;
}

/** Monday-based week start, in the viewer's local time. */
export function startOfWeek(date: Date): Date {
  const day = startOfDay(date);
  const offset = (day.getDay() + 6) % 7;
  return addDays(day, -offset);
}

export function sameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** `YYYY-MM-DD` in local time (for date inputs and API day parameters). */
export function isoDay(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** Value for `<input type="datetime-local">` from an ISO string or Date. */
export function toLocalInput(value: string | Date | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${isoDay(date)}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** Converts a datetime-local value (viewer's zone) to an ISO instant for the API. */
export function fromLocalInput(value: string): string | null {
  return value ? new Date(value).toISOString() : null;
}

export function formatTime(value: string | Date, language: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(language, { hour: "numeric", minute: "2-digit", timeZone }).format(
    new Date(value)
  );
}

export function formatDayLong(value: string | Date, language: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(language, {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone,
  }).format(new Date(value));
}

export function formatDateTime(value: string | Date, language: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(language, {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZone,
  }).format(new Date(value));
}

export function weekdayName(index: number, language: string, style: "long" | "short" = "long"): string {
  // 2024-01-01 was a Monday: index 0 = Monday, matching the API's weekday numbering.
  return new Intl.DateTimeFormat(language, { weekday: style }).format(new Date(2024, 0, 1 + index));
}

export function useMyBookings(role: "client" | "host", enabled = true) {
  return useQuery({
    queryKey: ["bookings", role],
    queryFn: () =>
      apiRequest<ConsultationBooking[]>(`/api/v1/scheduling/bookings/?role=${role}&upcoming=1`),
    enabled,
  });
}

export function icsUrl(bookingId: string): string {
  return `${process.env.NEXT_PUBLIC_API_BASE_URL ?? ""}/api/v1/scheduling/bookings/${bookingId}/ics/`;
}
