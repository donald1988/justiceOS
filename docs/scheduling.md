# Tasks, Schedule and Consultation Booking

App: `apps.scheduling`. Frontend: `/tasks`, `/schedule`, the directory booking picker, and "Your consultations" in the client portal.

## Model

Everything belongs to an `OrganizationMembership`, so paralegals and assistants without a public profile also get tasks and a calendar.

| Model | Purpose |
|---|---|
| `SchedulingProfile` | Time zone, online-booking opt-in, consultation length, buffer, minimum notice, booking window, daily limit, slot interval, offered meeting types, standing Teams / Zoom / Google Meet links, office address. |
| `AvailabilityWindow` | Weekly hours. `allow_bookings=False` marks hours used for tasks only, never offered to clients. Default hours are Monday to Friday, 09:00–12:00 and 13:00–17:00. |
| `CalendarEvent` | Meetings, consultations, focus blocks, personal time. `source` is `MANUAL`, `BOOKING` or `AUTO_PLAN`. |
| `Task` | Priority, status (to do / in progress / waiting / done / cancelled), due date, estimate, assignee (can be delegated within the firm), matter or client, and the focus block it was planned into. |
| `ConsultationBooking` | A client's booking, linked to its calendar event, its auto-created tasks and the `DirectoryInquiry` it created. Because of that inquiry, the existing "accept inquiry, convert to client" flow is unchanged. |

## Availability engine (`availability.py`)

Busy time is the member's blocking events, plus court events on matters they lead (assumed 2 hours long), each padded by the buffer. Weekly windows are read in the member's own time zone, so office hours stay correct across daylight-saving changes. Bookable slots also respect minimum notice, the booking window and the daily limit.

**Privacy:** the public endpoint returns free start times only, never titles or what the professional is busy with.

## The TODO list runs itself

**When a client books**, `book_consultation` does all of the following in one transaction. A row lock on the host's profile prevents double booking.

1. Re-validates that the slot is still free.
2. Creates the meeting details from the profile's standing link.
3. Creates the calendar event and a directory inquiry.
4. Creates tasks: run a conflict check (due 1 day before), prepare (due 1 hour before) and follow up (due 1 day after).
5. If no link is configured for the chosen video service, adds an **urgent** "Send the Teams/Zoom/Meet link" task.
6. Emails the client and the lawyer, each in their own time zone, and offers an `.ics` invite.

**Cancellation:** cancelling frees the slot, cancels the open automatic tasks and notifies the other party.

**Auto-plan** (`POST /tasks/auto-plan/`) places open, unscheduled tasks into free working hours:

- It orders tasks by earliest due date, then priority, then age.
- A task that cannot fit before its due date is returned as **at risk** instead of being scheduled late.
- Completing a task early releases its future focus block, so the time becomes bookable again.

## Meeting providers (`meetings.py`)

Today, Teams, Zoom and Google Meet use the professional's standing meeting room link. Phone calls use the client's number; in-person meetings use the office address.

Generating a link per meeting through Microsoft Graph `onlineMeetings`, the Zoom Meetings API or Google Calendar `conferenceData` would go behind `create_meeting()` once OAuth connections exist. No caller would need to change.

## API (`/api/v1/scheduling/`)

| Method & path | Who |
|---|---|
| `GET/PUT profile/` | Member (active organization) |
| `GET calendar/?start=&end=` returns a merged feed of events, court dates and deadlines; `POST calendar/` | Member |
| `PATCH/DELETE calendar/<id>/` | Event owner |
| `GET tasks/?scope=mine\|delegated&status=open\|done\|all`, `POST tasks/` | Member |
| `PATCH/DELETE tasks/<id>/` | Assignee or creator |
| `POST tasks/auto-plan/` `{days}` | Member |
| `GET professionals/<id>/availability/?start=&days=` | Public |
| `POST professionals/<id>/bookings/` | Signed-in user (throttled 20/hour) |
| `GET bookings/?role=client\|host&upcoming=1` | Signed-in user |
| `POST bookings/<id>/cancel/`, `GET bookings/<id>/ics/` | The client who booked, or the host |

## Next steps worth building

- OAuth calendar sync with Google and Microsoft 365 (two-way busy time) and per-meeting video links.
- Rescheduling links in confirmation emails, and reminder emails 24 hours and 1 hour before.
- Paid consultations: take a deposit at booking through the billing app.
- Firm-wide views: a team calendar for owners, and round-robin booking across a practice group.
