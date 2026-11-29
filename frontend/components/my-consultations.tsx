"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, MapPin, Phone, Video } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { formatDateTime, icsUrl, useMyBookings } from "@/lib/scheduling";
import type { ConsultationBooking } from "@/lib/types";

function Icon({ booking }: { booking: ConsultationBooking }) {
  if (booking.location_type === "PHONE") return <Phone size={14} aria-hidden="true" />;
  if (booking.location_type === "IN_PERSON") return <MapPin size={14} aria-hidden="true" />;
  return <Video size={14} aria-hidden="true" />;
}

/** Consultations the signed-in user booked through the directory (client side). */
export default function MyConsultations() {
  const { t, language } = useI18n();
  const queryClient = useQueryClient();
  const bookingsQuery = useMyBookings("client");
  const cancel = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/api/v1/scheduling/bookings/${id}/cancel/`, { method: "POST", body: {} }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["bookings"] }),
  });
  const bookings = bookingsQuery.data ?? [];

  return (
    <section className="panel matters-panel" style={{ marginBottom: 24 }}>
      <div className="panel-heading">
        <h2>{t("portal.consultations")}</h2>
      </div>
      <div className="matter-list">
        {bookingsQuery.isSuccess && bookings.length === 0 && (
          <p className="empty-state">{t("portal.noConsultations")}</p>
        )}
        {bookings.map((booking) => (
          <article className="matter-row consultation-row" key={booking.id}>
            <span className={booking.status === "CONFIRMED" ? "matter-status soon" : "matter-status"} aria-hidden="true" />
            <div className="matter-info">
              <strong>
                {formatDateTime(booking.start_at, language)} · {booking.professional_name}
              </strong>
              <span>
                <Icon booking={booking} /> {t(`location.${booking.location_type}` as MessageKey)} ·{" "}
                {booking.status === "CANCELLED" ? t("portal.cancelledLabel") : booking.location_detail}
              </span>
            </div>
            <div className="row-actions">
              {booking.status === "CONFIRMED" && booking.meeting_url && (
                <a className="small-button primary" href={booking.meeting_url} rel="noopener noreferrer" target="_blank">
                  {t("portal.join")}
                </a>
              )}
              <a aria-label={t("booking.addToCalendar")} className="icon-button compact" href={icsUrl(booking.id)}>
                <Download size={14} aria-hidden="true" />
              </a>
              {booking.status === "CONFIRMED" && (
                <button
                  className="small-button"
                  disabled={cancel.isPending}
                  onClick={() => {
                    if (window.confirm(t("portal.cancelConfirm"))) cancel.mutate(booking.id);
                  }}
                  type="button"
                >
                  {t("portal.cancel")}
                </button>
              )}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
