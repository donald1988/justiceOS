from pathlib import Path

from django.apps import AppConfig


class MattersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.matters"
    verbose_name = "Matters"
    path = str(Path(__file__).resolve().parent)
