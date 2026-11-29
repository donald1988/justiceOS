"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, ChevronLeft, ChevronRight, Download, MapPin, Video } from "lucide-react";
import { useState } from "react";

import AvailabilitySettings from "@/components/availability-settings";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import {
  addDays,
  formatDateTime,
  formatDayLong,
  formatTime,
  fromLocalInput,
  icsUrl,
  LOCATION_TYPES,
  sameDay,
  startOfWeek,
  useMyBookings,
} from "@/lib/scheduling";
import type { CalendarItem, CalendarItemKind } from "@/lib/types";

const FIRST_HOUR = 7;
const LAST_HOUR = 21;
const HOUR_HEIGHT = 48;
const EVENT_KINDS: CalendarItemKind[] = ["MEETING", "CONSULTATION", "COURT", "TASK_BLOCK", "PERSONAL", "OTHER"];

function position(item: CalendarItem, day: Date) {
  const dayStart = new Date(day);
  dayStart.setHours(FIRST_HOUR, 0, 0, 0);
  const dayEnd = new Date(day);
  dayEnd.setHours(LAST_HOUR, 0, 0, 0);
  const start = Math.max(new Date(item.start_at).getTime(), dayStart.getTime());
  const end = Math.min(new Date(item.end_at).getTime(), dayEnd.getTime());
  if (end <= start) return null;
  const minutesFromTop = (start - dayStart.getTime()) / 60000;
  const minutes = (end - start) / 60000;
  return { top: (minutesFromTop / 60) * HOUR_HEIGHT, height: Math.max((minutes / 60) * HOUR_HEIGHT, 18) };
}

export default function SchedulePage() {
  const { t, language } = useI18n();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"calendar" | "availability">("calendar");
  const [weekStart, setWeekStart] = useState(() => startOfWeek(new Date()));
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<CalendarItemKind>("MEETING");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [locationType, setLocationType] = useState("");
  const [locationDetail, setLocationDetail] = useState("");
  const [error, setError] = useState<string | null>(null);

  const weekEnd = addDays(weekStart, 7);
  const days = Array.from({ length: 7 }, (_, index) => addDays(weekStart, index));
  const today = new Date();

  const calendarQuery = useQuery({
    queryKey: ["calendar", weekStart.toISOString()],
    queryFn: () =>
      apiRequest<CalendarItem[]>(
        `/api/v1/scheduling/calendar/?start=${encodeURIComponent(weekStart.toISOString())}&end=${encodeURIComponent(weekEnd.toISOString())}`
      ),
  });
  const todayQuery = useQuery({
    queryKey: ["calendar", "today"],
    queryFn: () => {
      const dayStart = new Date();
      dayStart.setHours(0, 0, 0, 0);
      return apiRequest<CalendarItem[]>(
        `/api/v1/scheduling/calendar/?start=${encodeURIComponent(dayStart.toISOString())}&end=${encodeURIComponent(addDays(dayStart, 1).toISOString())}`
      );
    },
  });
  const bookingsQuery = useMyBookings("host");

  const createEvent = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/scheduling/calendar/", {
        method: "POST",
        body: {
          title,
          kind,
          start_at: fromLocalInput(start),
          end_at: fromLocalInput(end),
          location_type: locationType,
          location_detail: locationDetail,
        },
      }),
    onSuccess: async () => {
      setTitle("");
      setStart("");
      setEnd("");
      setLocationDetail("");
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["calendar"] });
    },
    onError: (mutationError) =>
      setError(
        mutationError instanceof ApiError ? formatApiErrorDetail(mutationError.detail) : t("schedule.failed")
      ),
  });

  const items = calendarQuery.data ?? [];
  const hours = Array.from({ length: LAST_HOUR - FIRST_HOUR }, (_, index) => FIRST_HOUR + index);
  const rangeLabel = `${formatDayLong(weekStart, language)} – ${formatDayLong(addDays(weekStart, 6), language)}`;

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("schedule.eyebrow")}</p>
          <h1>{t("schedule.title")}</h1>
        </div>
        <div className="auth-tabs schedule-tabs" role="tablist">
          <button
            aria-selected={tab === "calendar"}
            className={tab === "calendar" ? "auth-tab active" : "auth-tab"}
            onClick={() => setTab("calendar")}
            role="tab"
            type="button"
          >
            {t("schedule.tabCalendar")}
          </button>
          <button
            aria-selected={tab === "availability"}
            className={tab === "availability" ? "auth-tab active" : "auth-tab"}
            onClick={() => setTab("availability")}
            role="tab"
            type="button"
          >
            {t("schedule.tabAvailability")}
          </button>
        </div>
      </section>

      {tab === "availability" ? (
        <AvailabilitySettings />
      ) : (
        <section className="dashboard-grid">
          <section className="panel week-panel">
            <div className="panel-heading">
              <h2>{rangeLabel}</h2>
              <div className="row-actions">
                <button aria-label={t("schedule.prev")} className="icon-button compact" onClick={() => setWeekStart(addDays(weekStart, -7))} type="button">
                  <ChevronLeft size={16} aria-hidden="true" />
                </button>
                <button className="small-button" onClick={() => setWeekStart(startOfWeek(new Date()))} type="button">
                  {t("schedule.today")}
                </button>
                <button aria-label={t("schedule.next")} className="icon-button compact" onClick={() => setWeekStart(addDays(weekStart, 7))} type="button">
                  <ChevronRight size={16} aria-hidden="true" />
                </button>
              </div>
            </div>

            <div className="week-scroll">
              <div className="week-grid">
                <div className="week-corner" />
                {days.map((day) => (
                  <div className={sameDay(day, today) ? "week-day-head today" : "week-day-head"} key={day.toISOString()}>
                    <span>{new Intl.DateTimeFormat(language, { weekday: "short" }).format(day)}</span>
                    <b>{day.getDate()}</b>
                    <div className="week-deadlines">
                      {items
                        .filter((item) => item.type === "deadline" && sameDay(new Date(item.start_at), day))
                        .map((item) => (
                          <span className="deadline-chip" key={item.id} title={item.matter_title ?? ""}>
                            {item.title}
                          </span>
                        ))}
                    </div>
                  </div>
                ))}

                <div className="week-hours">
                  {hours.map((hour) => (
                    <span key={hour} style={{ height: HOUR_HEIGHT }}>
                      {formatTime(new Date(2024, 0, 1, hour), language)}
                    </span>
                  ))}
                </div>
                {days.map((day) => (
                  <div className="week-column" key={day.toISOString()} style={{ height: hours.length * HOUR_HEIGHT }}>
                    {sameDay(day, today) && today.getHours() >= FIRST_HOUR && today.getHours() < LAST_HOUR && (
                      <span
                        aria-hidden="true"
                        className="now-line"
                        style={{ top: ((today.getHours() - FIRST_HOUR) * 60 + today.getMinutes()) * (HOUR_HEIGHT / 60) }}
                      />
                    )}
                    {items
                      .filter((item) => item.type !== "deadline")
                      .map((item) => {
                        const box = position(item, day);
                        if (!box) return null;
                        return (
                          <div
                            className={`week-event kind-${item.kind.toLowerCase()}`}
                            key={`${item.type}-${item.id}-${day.getDate()}`}
                            style={{ top: box.top, height: box.height }}
                            title={`${item.title}\n${formatTime(item.start_at, language)} – ${formatTime(item.end_at, language)}${item.location_detail ? `\n${item.location_detail}` : ""}`}
                          >
                            <strong>{item.title}</strong>
                            <span>
                              {formatTime(item.start_at, language)}
                              {item.location_type ? ` · ${t(`location.${item.location_type}` as MessageKey)}` : ""}
                            </span>
                          </div>
                        );
                      })}
                  </div>
                ))}
              </div>
            </div>
          </section>

          <div className="schedule-side">
            <section className="panel">
              <div className="panel-heading">
                <h2>{t("schedule.agenda")}</h2>
              </div>
              <div className="agenda-list">
                {todayQuery.isSuccess && todayQuery.data.length === 0 && (
                  <p className="empty-state">{t("schedule.noItems")}</p>
                )}
                {todayQuery.data?.map((item) => (
                  <div className="agenda-item" key={`${item.type}-${item.id}`}>
                    <span className={`agenda-dot kind-${item.kind.toLowerCase()}`} aria-hidden="true" />
                    <div>
                      <strong>{item.title}</strong>
                      <small>
                        {item.type === "deadline"
                          ? `${t("kind.DEADLINE")} · ${formatTime(item.start_at, language)}`
                          : `${formatTime(item.start_at, language)} – ${formatTime(item.end_at, language)}`}
                        {item.location_detail ? ` · ${item.location_detail}` : ""}
                      </small>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            <section className="panel">
              <div className="panel-heading">
                <h2>{t("schedule.upcomingBookings")}</h2>
              </div>
              <div className="agenda-list">
                {bookingsQuery.isSuccess && bookingsQuery.data.filter((b) => b.status === "CONFIRMED").length === 0 && (
                  <p className="empty-state">{t("schedule.noBookings")}</p>
                )}
                {bookingsQuery.data
                  ?.filter((booking) => booking.status === "CONFIRMED")
                  .slice(0, 6)
                  .map((booking) => (
                    <div className="agenda-item" key={booking.id}>
                      <span className="agenda-dot kind-consultation" aria-hidden="true" />
                      <div>
                        <strong>{booking.name}</strong>
                        <small>
                          {formatDateTime(booking.start_at, language)} ·{" "}
                          {booking.location_type === "IN_PERSON" ? <MapPin size={11} aria-hidden="true" /> : <Video size={11} aria-hidden="true" />}{" "}
                          {t(`location.${booking.location_type}` as MessageKey)}
                        </small>
                      </div>
                      <a aria-label={t("booking.addToCalendar")} className="icon-button compact" href={icsUrl(booking.id)}>
                        <Download size={14} aria-hidden="true" />
                      </a>
                    </div>
                  ))}
              </div>
            </section>

            <section className="panel">
              <div className="panel-heading">
                <h2>{t("schedule.newEvent")}</h2>
              </div>
              <form
                className="simple-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  createEvent.mutate();
                }}
              >
                <label className="field-label" htmlFor="event-title">
                  {t("schedule.eventTitle")}
                </label>
                <input className="text-input" id="event-title" onChange={(event) => setTitle(event.target.value)} required value={title} />
                <label className="field-label" htmlFor="event-kind">
                  {t("schedule.kind")}
                </label>
                <select className="text-input" id="event-kind" onChange={(event) => setKind(event.target.value as CalendarItemKind)} value={kind}>
                  {EVENT_KINDS.map((value) => (
                    <option key={value} value={value}>
                      {t(`kind.${value}` as MessageKey)}
                    </option>
                  ))}
                </select>
                <div className="field-row">
                  <div>
                    <label className="field-label" htmlFor="event-start">
                      {t("schedule.start")}
                    </label>
                    <input
                      className="text-input"
                      id="event-start"
                      onChange={(event) => {
                        setStart(event.target.value);
                        if (!end && event.target.value) {
                          const startDate = new Date(event.target.value);
                          startDate.setHours(startDate.getHours() + 1);
                          const pad = (value: number) => String(value).padStart(2, "0");
                          setEnd(
                            `${startDate.getFullYear()}-${pad(startDate.getMonth() + 1)}-${pad(startDate.getDate())}T${pad(startDate.getHours())}:${pad(startDate.getMinutes())}`
                          );
                        }
                      }}
                      required
                      type="datetime-local"
                      value={start}
                    />
                  </div>
                  <div>
                    <label className="field-label" htmlFor="event-end">
                      {t("schedule.end")}
                    </label>
                    <input className="text-input" id="event-end" onChange={(event) => setEnd(event.target.value)} required type="datetime-local" value={end} />
                  </div>
                </div>
                <label className="field-label" htmlFor="event-location">
                  {t("schedule.location")}
                </label>
                <select className="text-input" id="event-location" onChange={(event) => setLocationType(event.target.value)} value={locationType}>
                  <option value="">{t("schedule.locationNone")}</option>
                  {LOCATION_TYPES.map((value) => (
                    <option key={value} value={value}>
                      {t(`location.${value}` as MessageKey)}
                    </option>
                  ))}
                </select>
                {locationType && (
                  <input
                    aria-label={t("schedule.locationDetail")}
                    className="text-input"
                    onChange={(event) => setLocationDetail(event.target.value)}
                    placeholder={t("schedule.locationDetail")}
                    style={{ marginTop: 8 }}
                    value={locationDetail}
                  />
                )}
                {error && <p className="field-error">{error}</p>}
                <button className="new-button auth-submit" disabled={createEvent.isPending} type="submit">
                  <CalendarPlus size={16} aria-hidden="true" /> {t("schedule.create")}
                </button>
              </form>
            </section>
          </div>
        </section>
      )}
    </>
  );
}
