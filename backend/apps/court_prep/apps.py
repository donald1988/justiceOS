from pathlib import Path

from django.apps import AppConfig


class CourtPrepConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.court_prep"
    verbose_name = "Court Preparation"
    path = str(Path(__file__).resolve().parent)
