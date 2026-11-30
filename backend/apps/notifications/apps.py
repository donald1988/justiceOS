from pathlib import Path

from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
    verbose_name = "In-app notifications"
    path = str(Path(__file__).resolve().parent)
