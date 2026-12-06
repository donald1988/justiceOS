from pathlib import Path

from django.apps import AppConfig


class ContractsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.contracts"
    verbose_name = "Contracts and e-signature"
    path = str(Path(__file__).resolve().parent)
