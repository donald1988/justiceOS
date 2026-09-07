"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, ChevronDown, ChevronUp, ListChecks } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import type { CourtEvent, CourtPreparationItem } from "@/lib/types";

const EVENT_TYPES: CourtEvent["event_type"][] = [
  "HEARING",
  "TRIAL",
  "DEPOSITION",
  "MEDIATION",
  "ARBITRATION",
  "OTHER",
];
const ITEM_TYPES: CourtPreparationItem["item_type"][] = ["TASK", "DOCUMENT", "EVIDENCE", "WITNESS"];

const STATUS_PILL_CLASS: Record<CourtEvent["status"], string> = {
  SCHEDULED: "",
  COMPLETED: "approved",
  CANCELLED: "rejected",
  POSTPONED: "needs-review",
  ARCHIVED: "generated",
};

function minDateTimeLocal(): string {
  const now = new Date();
  now.setSeconds(0, 0);
  return now.toISOString().slice(0, 16);
}

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function PreparationItems({ eventId }: { eventId: string }) {
  const queryClient = useQueryClient();
  const [itemType, setItemType] = useState<CourtPreparationItem["item_type"]>("TASK");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);

  const itemsQuery = useQuery({
    queryKey: ["court-prep-items", eventId],
    queryFn: () => apiRequest<CourtPreparationItem[]>(`/api/v1/court-prep/court-events/${eventId}/items/`),
  });

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["court-prep-items", eventId] });
    await queryClient.invalidateQueries({ queryKey: ["court-events"] });
  }

  async function handleAddItem(event: React.FormEvent) {
    event.preventDefault();
    if (!description.trim()) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/court-prep/court-events/${eventId}/items/`, {
        method: "POST",
        body: { item_type: itemType, description },
      });
      setDescription("");
      await refresh();
    } catch (submitError) {
      setError(submitError instanceof ApiError ? String(submitError.detail) : "Could not add checklist item.");
    }
  }

  async function handleToggle(item: CourtPreparationItem) {
    setError(null);
    try {
      await apiRequest(`/api/v1/court-prep/items/${item.id}/toggle/`, {
        method: "POST",
        body: { is_complete: !item.is_complete },
      });
      await refresh();
    } catch (submitError) {
      setError(submitError instanceof ApiError ? String(submitError.detail) : "Could not update item.");
    }
  }

  return (
    <div className="prep-items">
      {(itemsQuery.data ?? []).map((item) => (
        <label className={item.is_complete ? "prep-item complete" : "prep-item"} key={item.id}>
          <input checked={item.is_complete} onChange={() => handleToggle(item)} type="checkbox" />
          <strong>{item.description}</strong>
          <span className="subtle">{item.item_type}</span>
        </label>
      ))}
      {itemsQuery.data?.length === 0 && <p className="empty-state">No checklist items yet.</p>}

      <form className="inline-form" onSubmit={handleAddItem}>
        <select
          className="text-input"
          onChange={(event) => setItemType(event.target.value as CourtPreparationItem["item_type"])}
          value={itemType}
        >
          {ITEM_TYPES.map((type) => (
            <option key={type} value={type}>
              {type}
            </option>
          ))}
        </select>
        <input
          className="text-input"
          onChange={(event) => setDescription(event.target.value)}
          placeholder="Add a checklist item"
          value={description}
        />
        <button className="small-button primary" type="submit">
          Add
        </button>
      </form>
      {error && <p className="field-error">{error}</p>}
    </div>
  );
}

export default function CourtPrepPanel({ matterId }: { matterId: string }) {
  const queryClient = useQueryClient();
  const [expandedEventId, setExpandedEventId] = useState<string | null>(null);
  const [eventType, setEventType] = useState<CourtEvent["event_type"]>("HEARING");
  const [scheduledAt, setScheduledAt] = useState("");
  const [location, setLocation] = useState("");
  const [error, setError] = useState<string | null>(null);

  const eventsQuery = useQuery({
    queryKey: ["court-events", matterId],
    queryFn: () => apiRequest<CourtEvent[]>(`/api/v1/court-prep/matters/${matterId}/court-events/`),
  });

  async function handleCreate(event: React.FormEvent) {
    event.preventDefault();
    if (!scheduledAt) {
      setError("Choose a date and time.");
      return;
    }
    setError(null);
    try {
      await apiRequest(`/api/v1/court-prep/matters/${matterId}/court-events/`, {
        method: "POST",
        body: {
          event_type: eventType,
          scheduled_at: new Date(scheduledAt).toISOString(),
          location,
        },
      });
      setScheduledAt("");
      setLocation("");
      await queryClient.invalidateQueries({ queryKey: ["court-events", matterId] });
    } catch (submitError) {
      setError(submitError instanceof ApiError ? formatApiErrorDetail(submitError.detail) : "Could not create court event.");
    }
  }

  const events = eventsQuery.data ?? [];

  return (
    <section className="panel matters-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Court preparation</p>
          <h2>Upcoming events</h2>
        </div>
      </div>

      <div className="matter-list">
        {events.length === 0 && <p className="empty-state">No court events scheduled yet.</p>}
        {events.map((event) => {
          const expanded = expandedEventId === event.id;
          return (
            <div className="event-card" key={event.id}>
              <button
                className="event-card-header"
                onClick={() => setExpandedEventId(expanded ? null : event.id)}
                type="button"
              >
                <div className="matter-info">
                  <strong>
                    <CalendarClock size={14} aria-hidden="true" /> {event.event_type} &middot; {formatDateTime(event.scheduled_at)}
                  </strong>
                  <span>{event.location || "Location not set"}</span>
                  {event.status !== "SCHEDULED" && (
                    <span className={`status-pill ${STATUS_PILL_CLASS[event.status]}`}>{event.status}</span>
                  )}
                  <span className="readiness-bar" aria-hidden="true">
                    <i style={{ width: `${event.readiness_percentage}%` }} />
                  </span>
                  <span className="subtle">{event.readiness_percentage}% ready</span>
                </div>
                {expanded ? <ChevronUp size={16} aria-hidden="true" /> : <ChevronDown size={16} aria-hidden="true" />}
              </button>
              {expanded && <PreparationItems eventId={event.id} />}
            </div>
          );
        })}
      </div>

      <form className="simple-form" onSubmit={handleCreate}>
        <label className="field-label" htmlFor="event-type">
          New court event
        </label>
        <select
          className="text-input"
          id="event-type"
          onChange={(event) => setEventType(event.target.value as CourtEvent["event_type"])}
          value={eventType}
        >
          {EVENT_TYPES.map((type) => (
            <option key={type} value={type}>
              {type}
            </option>
          ))}
        </select>

        <label className="field-label" htmlFor="event-scheduled-at">
          Date and time
        </label>
        <input
          className="text-input"
          id="event-scheduled-at"
          min={minDateTimeLocal()}
          onChange={(event) => setScheduledAt(event.target.value)}
          type="datetime-local"
          value={scheduledAt}
        />

        <label className="field-label" htmlFor="event-location">
          Location
        </label>
        <input
          className="text-input"
          id="event-location"
          onChange={(event) => setLocation(event.target.value)}
          value={location}
        />

        {error && <p className="field-error">{error}</p>}

        <button className="new-button auth-submit" type="submit">
          <ListChecks size={16} aria-hidden="true" /> Schedule event
        </button>
      </form>
    </section>
  );
}
