from pathlib import Path

from django.apps import AppConfig


class SchedulingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.scheduling"
    verbose_name = "Scheduling, tasks & consultation booking"
    path = str(Path(__file__).resolve().parent)
