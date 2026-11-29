from django.contrib import admin

from .models import AvailabilityWindow, CalendarEvent, ConsultationBooking, SchedulingProfile, Task


class AvailabilityWindowInline(admin.TabularInline):
    model = AvailabilityWindow
    extra = 0


@admin.register(SchedulingProfile)
class SchedulingProfileAdmin(admin.ModelAdmin):
    list_display = ("membership", "timezone", "accepts_online_booking", "consultation_minutes")
    inlines = [AvailabilityWindowInline]


@admin.register(ConsultationBooking)
class ConsultationBookingAdmin(admin.ModelAdmin):
    list_display = ("name", "host", "start_at", "location_type", "status")
    list_filter = ("status", "location_type")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "assignee", "priority", "status", "due_at", "source")
    list_filter = ("status", "priority", "source")


@admin.register(CalendarEvent)
class CalendarEventAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "kind", "start_at", "end_at", "status", "source")
    list_filter = ("kind", "status", "source")
