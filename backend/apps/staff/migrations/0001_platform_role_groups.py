"""Creates the platform role groups. Existing staff accounts were all verification reviewers
before roles existed, so they keep exactly that access."""

from django.db import migrations

ROLE_GROUPS = {
    "verification_reviewer": "Platform: verification reviewers",
    "platform_auditor": "Platform: auditors",
}


def create_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    User = apps.get_model("accounts", "User")
    groups = {role: Group.objects.get_or_create(name=name)[0] for role, name in ROLE_GROUPS.items()}
    for user in User.objects.filter(is_staff=True, is_superuser=False):
        user.groups.add(groups["verification_reviewer"])


def remove_groups(apps, schema_editor):
    apps.get_model("auth", "Group").objects.filter(name__in=ROLE_GROUPS.values()).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("accounts", "0007_must_change_password"),
    ]

    operations = [migrations.RunPython(create_groups, remove_groups)]
