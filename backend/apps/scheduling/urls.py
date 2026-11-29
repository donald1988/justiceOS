from django.urls import path

from .views import (
    AutoPlanView,
    BookingCancelView,
    BookingCreateView,
    BookingIcsView,
    BookingListView,
    CalendarEventDetailView,
    CalendarView,
    PublicAvailabilityView,
    SchedulingProfileView,
    TaskDetailView,
    TaskListView,
)

urlpatterns = [
    path("profile/", SchedulingProfileView.as_view(), name="scheduling-profile"),
    path("calendar/", CalendarView.as_view(), name="scheduling-calendar"),
    path("calendar/<uuid:event_id>/", CalendarEventDetailView.as_view(), name="scheduling-event"),
    path("tasks/", TaskListView.as_view(), name="scheduling-tasks"),
    path("tasks/auto-plan/", AutoPlanView.as_view(), name="scheduling-auto-plan"),
    path("tasks/<uuid:task_id>/", TaskDetailView.as_view(), name="scheduling-task"),
    path(
        "professionals/<uuid:professional_id>/availability/",
        PublicAvailabilityView.as_view(),
        name="scheduling-public-availability",
    ),
    path(
        "professionals/<uuid:professional_id>/bookings/",
        BookingCreateView.as_view(),
        name="scheduling-booking-create",
    ),
    path("bookings/", BookingListView.as_view(), name="scheduling-bookings"),
    path(
        "bookings/<uuid:booking_id>/cancel/",
        BookingCancelView.as_view(),
        name="scheduling-booking-cancel",
    ),
    path(
        "bookings/<uuid:booking_id>/ics/", BookingIcsView.as_view(), name="scheduling-booking-ics"
    ),
]
