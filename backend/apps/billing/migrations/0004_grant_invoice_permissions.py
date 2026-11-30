"""Grants the new invoicing permissions to existing organizations' system roles, matching what
`create_organization` gives new ones (firm owners and attorneys)."""

from django.db import migrations

PERMISSIONS = {
    "billing.invoice_view": "View client invoices and payments.",
    "billing.invoice_manage": "Create, issue and void client invoices and record payments.",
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
        ("billing", "0003_client_invoicing"),
        ("organizations", "0004_backfill_organization_country"),
    ]

    operations = [migrations.RunPython(grant, revoke)]
