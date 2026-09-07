import uuid

from django.db import migrations

PLANS = [
    (
        "FREE",
        "Free",
        "For evaluating JusticeOS: a couple of seats and a handful of active matters.",
        0,
        2,
        3,
    ),
    (
        "SOLO",
        "Solo Practitioner",
        "For an individual attorney running their own practice with unlimited matters.",
        3900,
        1,
        None,
    ),
    (
        "TEAM",
        "Team",
        "For growing firms: shared matters, client portal, AI assistant, and court prep for the whole team.",
        14900,
        10,
        None,
    ),
    (
        "ENTERPRISE",
        "Enterprise",
        "For large firms and legal departments needing unlimited seats, SSO, and dedicated support. Contact sales.",
        0,
        None,
        None,
    ),
]


def seed_plans(apps, schema_editor):
    SubscriptionPlan = apps.get_model("billing", "SubscriptionPlan")
    for sort_order, (code, name, description, price_cents, seat_limit, matter_limit) in enumerate(
        PLANS
    ):
        SubscriptionPlan.objects.get_or_create(
            code=code,
            defaults={
                "id": uuid.uuid4(),
                "name": name,
                "description": description,
                "price_cents": price_cents,
                "seat_limit": seat_limit,
                "matter_limit": matter_limit,
                "sort_order": sort_order,
            },
        )


def remove_plans(apps, schema_editor):
    SubscriptionPlan = apps.get_model("billing", "SubscriptionPlan")
    SubscriptionPlan.objects.filter(code__in=[code for code, *_ in PLANS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_plans, remove_plans),
    ]
