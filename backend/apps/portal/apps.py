from pathlib import Path

from django.apps import AppConfig


class PortalConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.portal"
    verbose_name = "Client Portal"
    path = str(Path(__file__).resolve().parent)
