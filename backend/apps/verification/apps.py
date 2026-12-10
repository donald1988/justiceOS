from django.apps import AppConfig


class VerificationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.verification"
    verbose_name = "Lawyer verification"

    def ready(self) -> None:
        from . import signals  # noqa: F401
