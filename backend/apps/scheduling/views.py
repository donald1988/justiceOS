from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.clients.models import Client
from apps.matters.models import Matter
from apps.organizations.models import OrganizationMembership
from apps.professionals.models import LegalProfessional

from .availability import bookable_slots
from .models import CalendarEvent, ConsultationBooking, Task
from .serializers import (
    AutoPlanSerializer,
    BookingCancelSerializer,
    BookingCreateSerializer,
    BookingSerializer,
    CalendarEventSerializer,
    CalendarEventWriteSerializer,
    SchedulingProfileSerializer,
    TaskSerializer,
    TaskWriteSerializer,
)
from .services import (
    auto_plan_tasks,
    book_consultation,
    build_ics,
    calendar_feed,
    cancel_booking,
    create_event,
    create_task,
    get_or_create_scheduling_profile,
    host_membership_for,
    update_event,
    update_scheduling_profile,
    update_task,
)


def _active_membership(request):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization", "user")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


def _no_org():
    return Response({"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST)


def _bad(error: ValidationError):
    return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)


def _resolve_links(membership, data: dict) -> dict:
    """Swap *_id inputs for org-scoped objects; unknown IDs are a validation error."""
    resolved = dict(data)
    if "matter_id" in resolved:
        matter_id = resolved.pop("matter_id")
        resolved["matter"] = (
            Matter.objects.filter(id=matter_id, organization_id=membership.organization_id).first()
            if matter_id
            else None
        )
        if matter_id and resolved["matter"] is None:
            raise ValidationError("Matter not found.")
    if "client_id" in resolved:
        client_id = resolved.pop("client_id")
        resolved["client"] = (
            Client.objects.filter(id=client_id, organization_id=membership.organization_id).first()
            if client_id
            else None
        )
        if client_id and resolved["client"] is None:
            raise ValidationError("Client not found.")
    if "assignee_id" in resolved:
        resolved["assignee"] = OrganizationMembership.objects.filter(
            id=resolved.pop("assignee_id"),
            organization_id=membership.organization_id,
            is_active=True,
        ).first()
        if resolved["assignee"] is None:
            raise ValidationError("Assignee must be an active member of your organization.")
    return resolved


# --- my scheduling profile -------------------------------------------------------------------


class SchedulingProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return _no_org()
        profile = get_or_create_scheduling_profile(membership)
        return Response(SchedulingProfileSerializer(profile).data)

    def put(self, request):
        membership = _active_membership(request)
        if membership is None:
            return _no_org()
        serializer = SchedulingProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        fields = dict(serializer.validated_data)
        windows = fields.pop("windows", None)
        try:
            profile = update_scheduling_profile(
                profile=get_or_create_scheduling_profile(membership),
                fields=fields,
                windows=windows,
            )
        except ValidationError as error:
            return _bad(error)
        return Response(SchedulingProfileSerializer(profile).data)


# --- calendar --------------------------------------------------------------------------------


def _range(request) -> tuple[datetime, datetime]:
    start = parse_datetime(request.query_params.get("start", "") or "")
    end = parse_datetime(request.query_params.get("end", "") or "")
    start = start or timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    end = end or start + timedelta(days=7)
    if timezone.is_naive(start):
        start = timezone.make_aware(start)
    if timezone.is_naive(end):
        end = timezone.make_aware(end)
    return start, min(end, start + timedelta(days=62))


class CalendarView(APIView):
    """`GET ?start=&end=` returns one merged, typed feed; `POST` creates an event."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return _no_org()
        start, end = _range(request)
        items = []
        for item in calendar_feed(membership=membership, start=start, end=end):
            if item["type"] == "event":
                items.append({"type": "event", **CalendarEventSerializer(item["event"]).data})
            elif item["type"] == "court":
                court = item["court"]
                items.append(
                    {
                        "type": "court",
                        "id": str(court.id),
                        "title": f"{court.get_event_type_display()}: {court.matter.title}",
                        "start_at": court.scheduled_at,
                        "end_at": item["end_at"],
                        "location_detail": court.location,
                        "matter": str(court.matter_id),
                        "matter_title": court.matter.title,
                        "kind": "COURT",
                        "status": "CONFIRMED",
                    }
                )
            else:
                deadline = item["deadline"]
                items.append(
                    {
                        "type": "deadline",
                        "id": str(deadline.id),
                        "title": deadline.title,
                        "start_at": deadline.due_at,
                        "end_at": deadline.due_at,
                        "matter": str(deadline.matter_id),
                        "matter_title": deadline.matter.title,
                        "kind": "DEADLINE",
                        "status": "CONFIRMED",
                    }
                )
        return Response(items)

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return _no_org()
        serializer = CalendarEventWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            event = create_event(
                membership=membership,
                user=request.user,
                **_resolve_links(membership, serializer.validated_data),
            )
        except ValidationError as error:
            return _bad(error)
        return Response(CalendarEventSerializer(event).data, status=status.HTTP_201_CREATED)


class CalendarEventDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def _event(self, request, event_id):
        membership = _active_membership(request)
        if membership is None:
            return None, None
        return membership, CalendarEvent.objects.filter(id=event_id, owner=membership).first()

    def patch(self, request, event_id):
        membership, event = self._event(request, event_id)
        if event is None:
            return Response({"detail": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = CalendarEventWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            event = update_event(
                event=event,
                membership=membership,
                **_resolve_links(membership, serializer.validated_data),
            )
        except ValidationError as error:
            return _bad(error)
        return Response(CalendarEventSerializer(event).data)

    def delete(self, request, event_id):
        _, event = self._event(request, event_id)
        if event is None:
            return Response({"detail": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        if event.source == CalendarEvent.Source.BOOKING:
            return Response(
                {"detail": "Cancel the consultation booking instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        event.status = CalendarEvent.Status.CANCELLED
        event.save(update_fields=["status", "updated_at"])
        Task.objects.filter(scheduled_event=event).update(scheduled_event=None)
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- tasks -----------------------------------------------------------------------------------


def _visible_tasks(membership):
    return Task.objects.filter(organization_id=membership.organization_id).filter(
        Q(assignee=membership) | Q(created_by_id=membership.user_id)
    )


class TaskListView(APIView):
    """`?scope=mine` (default, assigned to me) | `delegated` (I assigned to others);
    `?status=open|done|all`."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return _no_org()
        tasks = _visible_tasks(membership).select_related(
            "assignee__user", "matter", "client", "scheduled_event"
        )
        if request.query_params.get("scope") == "delegated":
            tasks = tasks.filter(created_by_id=membership.user_id).exclude(assignee=membership)
        else:
            tasks = tasks.filter(assignee=membership)
        task_status = request.query_params.get("status", "open")
        if task_status == "open":
            tasks = tasks.filter(status__in=Task.OPEN_STATUSES)
        elif task_status == "done":
            tasks = tasks.filter(status=Task.Status.DONE).order_by("-completed_at")[:100]
        return Response(TaskSerializer(tasks, many=True).data)

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return _no_org()
        serializer = TaskWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            task = create_task(
                membership=membership,
                user=request.user,
                **_resolve_links(membership, serializer.validated_data),
            )
        except ValidationError as error:
            return _bad(error)
        return Response(TaskSerializer(task).data, status=status.HTTP_201_CREATED)


class TaskDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, task_id):
        membership = _active_membership(request)
        if membership is None:
            return _no_org()
        task = _visible_tasks(membership).filter(id=task_id).first()
        if task is None:
            return Response({"detail": "Task not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = TaskWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            task = update_task(
                task=task,
                membership=membership,
                **_resolve_links(membership, serializer.validated_data),
            )
        except ValidationError as error:
            return _bad(error)
        return Response(TaskSerializer(task).data)

    def delete(self, request, task_id):
        membership = _active_membership(request)
        if membership is None:
            return _no_org()
        task = _visible_tasks(membership).filter(id=task_id).first()
        if task is None:
            return Response({"detail": "Task not found."}, status=status.HTTP_404_NOT_FOUND)
        update_task(task=task, membership=membership, status=Task.Status.CANCELLED)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AutoPlanView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return _no_org()
        serializer = AutoPlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = auto_plan_tasks(
            membership=membership, user=request.user, days=serializer.validated_data["days"]
        )
        return Response(
            {
                "scheduled": TaskSerializer(result.scheduled, many=True).data,
                "at_risk": TaskSerializer(result.at_risk, many=True).data,
            }
        )


# --- public booking --------------------------------------------------------------------------


def _bookable_professional(professional_id):
    professional = (
        LegalProfessional.objects.filter(
            id=professional_id, is_public_listed=True, organization__is_active=True
        )
        .select_related("user", "organization")
        .first()
    )
    if professional is None:
        return None, None
    host = host_membership_for(professional)
    if host is None:
        return None, None
    profile = get_or_create_scheduling_profile(host)
    if not profile.accepts_online_booking:
        return professional, None
    return professional, profile


class PublicAvailabilityView(APIView):
    """Free start times only — never what the professional is busy with.
    `?start=YYYY-MM-DD&days=7`."""

    permission_classes = [permissions.AllowAny]

    def get(self, request, professional_id):
        professional, profile = _bookable_professional(professional_id)
        if professional is None:
            return Response({"detail": "Listing not found."}, status=status.HTTP_404_NOT_FOUND)
        if profile is None:
            return Response({"accepts_online_booking": False, "slots": []})
        start_day = (
            parse_date(request.query_params.get("start", "") or "")
            or timezone.now().astimezone(ZoneInfo(profile.timezone)).date()
        )
        try:
            days = max(1, min(int(request.query_params.get("days", 7)), 31))
        except ValueError:
            days = 7
        slots = bookable_slots(profile, start_day, days)
        last_day = date.today() + timedelta(days=profile.booking_window_days)
        return Response(
            {
                "accepts_online_booking": True,
                "timezone": profile.timezone,
                "duration_minutes": profile.consultation_minutes,
                "locations": profile.offered_locations,
                "booking_window_ends": last_day,
                "slots": [slot.isoformat() for slot in slots],
            }
        )


class BookingThrottle(UserRateThrottle):
    rate = "20/hour"


class BookingCreateView(APIView):
    """Booking requires an account so the contact is a real, verified email."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [BookingThrottle]

    def post(self, request, professional_id):
        professional, profile = _bookable_professional(professional_id)
        if professional is None or profile is None:
            return Response(
                {"detail": "This professional is not accepting online bookings."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = BookingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            booking = book_consultation(
                professional=professional, requested_by=request.user, **serializer.validated_data
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_409_CONFLICT)
        return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)


def _accessible_booking(request, booking_id):
    """Visible to the client who booked it and to the hosting professional."""
    booking = (
        ConsultationBooking.objects.select_related("host__user", "organization", "event")
        .filter(id=booking_id)
        .filter(Q(requested_by=request.user) | Q(host__user=request.user, host__is_active=True))
        .first()
    )
    return booking


class BookingListView(APIView):
    """`?role=client` (default: consultations I booked) | `host` (booked with me)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        bookings = ConsultationBooking.objects.select_related("host__user", "organization")
        if request.query_params.get("role") == "host":
            membership = _active_membership(request)
            if membership is None:
                return _no_org()
            bookings = bookings.filter(host=membership)
        else:
            bookings = bookings.filter(requested_by=request.user)
        if request.query_params.get("upcoming") in ("1", "true"):
            bookings = bookings.filter(end_at__gte=timezone.now())
        return Response(BookingSerializer(bookings, many=True).data)


class BookingCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, booking_id):
        booking = _accessible_booking(request, booking_id)
        if booking is None:
            return Response({"detail": "Booking not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = BookingCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            booking = cancel_booking(
                booking=booking, cancelled_by=request.user, **serializer.validated_data
            )
        except ValidationError as error:
            return _bad(error)
        return Response(BookingSerializer(booking).data)


class BookingIcsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, booking_id):
        booking = _accessible_booking(request, booking_id)
        if booking is None:
            return Response({"detail": "Booking not found."}, status=status.HTTP_404_NOT_FOUND)
        response = HttpResponse(build_ics(booking), content_type="text/calendar; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="consultation-{booking.id}.ics"'
        return response
