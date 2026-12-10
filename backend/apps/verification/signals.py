"""Re-check a lawyer when something their verification depends on changes."""

from django.contrib.auth import get_user_model
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from apps.accounts.models import MFAConfiguration

User = get_user_model()
WATCHED = {"first_name", "last_name", "is_email_verified"}


@receiver(pre_save, sender=User)
def remember_previous_values(sender, instance, update_fields=None, **kwargs):
    if instance.pk is None or (update_fields is not None and not WATCHED & set(update_fields)):
        instance._verification_before = None
        return
    instance._verification_before = (
        User.objects.filter(pk=instance.pk)
        .values("first_name", "last_name", "is_email_verified")
        .first()
    )


@receiver(post_save, sender=User)
def recheck_after_user_change(sender, instance, created, **kwargs):
    before = getattr(instance, "_verification_before", None)
    if created or not before:
        return
    renamed = (before["first_name"], before["last_name"]) != (
        instance.first_name,
        instance.last_name,
    )
    email_changed = before["is_email_verified"] != instance.is_email_verified
    if not (renamed or email_changed):
        return
    from . import services
    from .models import VerificationFlag

    if renamed and services.identity_is_valid(services.latest_identity(instance)):
        services.open_flag(
            kind=VerificationFlag.Kind.NAME_CHANGED,
            severity=VerificationFlag.Severity.BLOCKING,
            user=instance,
            detail=(
                f"Name changed from {before['first_name']} {before['last_name']} to "
                f"{instance.first_name} {instance.last_name} after the ID check."
            ),
        )
    services.refresh_user(instance)


@receiver(post_save, sender=MFAConfiguration)
@receiver(post_delete, sender=MFAConfiguration)
def recheck_after_mfa_change(sender, instance, **kwargs):
    from . import services

    services.refresh_user(instance.user)
