"""Gives existing firms' owner and attorney roles the new contract permission, matching what
`create_organization` gives new firms."""

from django.db import migrations

PERMISSIONS = {
    "contract.manage": "Create contracts and templates and send them for e-signature.",
}


def grant(apps, schema_editor):
    Permission = apps.get_model("organizations", "Permission")
    Role = apps.get_model("organizations", "Role")
    RolePermission = apps.get_model("organizations", "RolePermission")
    permissions = [
        Permission.objects.get_or_create(code=code, defaults={"description": description})[0]
        for code, description in PERMISSIONS.items()
    ]
    for role in Role.objects.filter(key__in=["firm_owner", "attorney"], is_system=True):
        for permission in permissions:
            RolePermission.objects.get_or_create(role=role, permission=permission)


def revoke(apps, schema_editor):
    RolePermission = apps.get_model("organizations", "RolePermission")
    RolePermission.objects.filter(permission__code__in=PERMISSIONS).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("contracts", "0002_seed_starter_templates"),
        ("organizations", "0005_organization_public_description_organization_website"),
    ]

    operations = [migrations.RunPython(grant, revoke)]
