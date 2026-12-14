"""Ready-to-use test logins: 3 firms, each with a firm admin, a lawyer and a connected client,
plus the JusticeOS platform team: an administrator (superuser), a verification reviewer and an
auditor (see _seed_platform_team).

    python manage.py seed_test_accounts [--password "..."]

Safe to re-run: accounts are found by email, passwords are reset to the given one, nothing is
duplicated. All emails are confirmed and no password change is required. For development and
demos only; never run it against production.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import UserProfile
from apps.clients.models import Client, ClientPortalAccess
from apps.clients.services import create_client, grant_portal_access
from apps.jurisdictions.models import Country, Language
from apps.matters.models import Matter, MatterParticipant
from apps.matters.services import create_matter
from apps.organizations.models import Organization, OrganizationMembership, Role
from apps.organizations.services import create_organization

DEFAULT_PASSWORD = "JusticeTest2026!"  # noqa: S105 - documented development-only credential
DOMAIN = "justiceos.test"

FIRMS = [
    {
        "key": "atlas",
        "name": "Atlas Legal Group",
        "country": "US",
        "language": "en",
        "timezone": "America/Chicago",
        "admin": ("Avery", "Atlas"),
        "lawyer": ("Logan", "Reyes"),
        "client": ("Casey", "Morgan"),
        "matter": "Commercial lease dispute",
        "licence": "US-TX",
        "bar_number": "24000001",
        "city": "Austin",
        "type": "FAMILY_LAW_ATTORNEY",
        "areas": ["FAMILY_LAW", "REAL_ESTATE"],
        "languages": ["en", "es"],
        "bio": "Family and property lawyer in Austin: custody, divorce, landlord-tenant.",
    },
    {
        "key": "lumiere",
        "name": "Lumière Avocats",
        "country": "FR",
        "language": "fr",
        "timezone": "Europe/Paris",
        "admin": ("Amélie", "Lumière"),
        "lawyer": ("Louis", "Martin"),
        "client": ("Claire", "Dubois"),
        "matter": "Divorce par consentement mutuel",
        "licence": "FR",
        "bar_number": "Barreau de Paris",
        "city": "Paris",
        "type": "FAMILY_LAW_ATTORNEY",
        "areas": ["FAMILY_LAW", "ESTATE_PLANNING"],
        "languages": ["fr", "en"],
        "bio": "Avocat en droit de la famille et des successions à Paris.",
    },
    {
        "key": "mbeki",
        "name": "Mbeki & Associés",
        "country": "CM",
        "language": "fr",
        "timezone": "Africa/Douala",
        "admin": ("Aïcha", "Mbeki"),
        "lawyer": ("Léon", "Nkoulou"),
        "client": ("Chantal", "Ewane"),
        "matter": "Constitution d'une SARL (OHADA)",
        "licence": "CM",
        "bar_number": "CM-TEST-001",
        "city": "Douala",
        "type": "CORPORATE_ATTORNEY",
        "areas": ["CORPORATE", "COMMERCIAL"],
        "languages": ["fr", "en"],
        "bio": "Avocat d'affaires à Douala : sociétés, contrats commerciaux et droit OHADA.",
    },
]


class Command(BaseCommand):
    help = "Create (or reset) 3 firms with a firm admin, a lawyer and a connected client each."

    def add_arguments(self, parser):
        parser.add_argument("--password", default=DEFAULT_PASSWORD)

    def handle(self, *args, **options):
        if not settings.DEBUG and not getattr(settings, "ALLOW_TEST_SEED", False):
            raise CommandError("Refusing to create test accounts when DEBUG is off.")
        password = options["password"]
        rows = []
        with transaction.atomic():
            for firm in FIRMS:
                rows.extend(self._seed_firm(firm, password))
            rows.extend(self._seed_platform_team(password))
        self.stdout.write(self.style.SUCCESS(f"Test accounts ready (password: {password})"))
        for role, firm_name, email in rows:
            self.stdout.write(f"  {role:<11} {firm_name:<22} {email}")

    def _subscription(self, key, organization):
        """Atlas pays its Team plan, Lumière is a month behind on it, Mbeki stays on Free, so
        /staff/subscriptions has a paying, a past-due and a free firm to show."""
        from datetime import timedelta

        from django.utils import timezone

        from apps.billing.models import (
            OrganizationSubscription,
            SubscriptionCharge,
            SubscriptionPlan,
        )
        from apps.billing.subscriptions import open_period, refresh_status

        subscription = OrganizationSubscription.objects.get(organization=organization)
        SubscriptionCharge.objects.filter(organization=organization).delete()
        if key == "mbeki":
            subscription.plan = SubscriptionPlan.objects.get(code="FREE")
            subscription.status = OrganizationSubscription.Status.ACTIVE
            subscription.save()
            return
        subscription.plan = SubscriptionPlan.objects.get(code="TEAM")
        subscription.status = OrganizationSubscription.Status.ACTIVE
        subscription.save()
        started = timezone.now() - timedelta(days=40)
        first = open_period(subscription, started)
        second = open_period(subscription, subscription.current_period_end)
        for charge in (first, second):
            if charge and (key == "atlas" or charge is first):
                charge.status = SubscriptionCharge.Status.PAID
                charge.method = SubscriptionCharge.Method.BANK_TRANSFER
                charge.paid_at = charge.period_start + timedelta(days=2)
                charge.reference = f"SEED-{key.upper()}"
                charge.save()
        if key == "lumiere" and second:
            # Lumière's second month fell due a while ago and is still unpaid.
            second.due_date = timezone.localdate() - timedelta(days=12)
            second.save(update_fields=["due_date"])
        refresh_status(subscription)

    def _platform_account(self, email, first, last, password, roles):
        from apps.staff.services import set_roles

        user, _ = get_user_model().objects.get_or_create(
            email=email, defaults={"first_name": first, "last_name": last}
        )
        user.is_active = True
        user.is_email_verified = True
        user.must_change_password = False
        user.set_password(password)
        user.save()
        set_roles(user, roles)
        return user

    def _seed_platform_team(self, password):
        """JusticeOS's own team, one account per platform role:
        - admin@     platform administrator (superuser): the only role that can add staff and
                     grant roles (/staff/team), plus everything below and the Django admin.
                     In production create the first one with `manage.py createsuperuser`.
        - reviewer@  verification reviewer: decides lawyer checks at /staff/verification.
        - auditor@   platform auditor: reads reports and the audit trail at /staff/insights."""
        team = [
            ("Superuser", f"admin@{DOMAIN}", "Ada", "Admin", {"superuser"}),
            ("Reviewer", f"reviewer@{DOMAIN}", "Riley", "Review", {"verification_reviewer"}),
            ("Auditor", f"auditor@{DOMAIN}", "Avery", "Audit", {"platform_auditor"}),
        ]
        return [
            (
                label,
                "JusticeOS platform",
                self._platform_account(email, first, last, password, roles).email,
            )
            for label, email, first, last, roles in team
        ]

    def _user(self, email, first, last, password, firm):
        user, _created = get_user_model().objects.get_or_create(
            email=email, defaults={"first_name": first, "last_name": last}
        )
        user.first_name, user.last_name = first, last
        user.is_active = True
        user.is_email_verified = True
        user.must_change_password = False
        user.set_password(password)
        user.save()
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.display_name = f"{first} {last}"
        profile.country = Country.objects.filter(code=firm["country"]).first()
        profile.language = Language.objects.filter(code=firm["language"]).first()
        profile.timezone = firm["timezone"]
        profile.save()
        return user

    def _seed_firm(self, firm, password):
        key = firm["key"]
        admin = self._user(f"admin.{key}@{DOMAIN}", *firm["admin"], password, firm)
        lawyer = self._user(f"lawyer.{key}@{DOMAIN}", *firm["lawyer"], password, firm)
        client_user = self._user(f"client.{key}@{DOMAIN}", *firm["client"], password, firm)

        owner_membership = (
            OrganizationMembership.objects.filter(user=admin, organization__name=firm["name"])
            .select_related("organization")
            .first()
        )
        if owner_membership is None:
            result = create_organization(
                owner=admin,
                name=firm["name"],
                timezone=firm["timezone"],
                organization_type=Organization.OrganizationType.LAW_FIRM,
                country=firm["country"],
                default_language=firm["language"],
            )
            organization, owner_membership = result.organization, result.membership
        else:
            organization = owner_membership.organization

        attorney_role = Role.objects.get(organization=organization, key="attorney")
        lawyer_membership, _ = OrganizationMembership.objects.update_or_create(
            organization=organization,
            user=lawyer,
            defaults={"role": attorney_role, "is_active": True, "deactivated_at": None},
        )

        client = Client.objects.filter(
            organization=organization, primary_email=client_user.email
        ).first() or create_client(
            organization=organization,
            created_by=admin,
            display_name=f"{client_user.first_name} {client_user.last_name}",
            primary_email=client_user.email,
            country=firm["country"],
            preferred_language=firm["language"],
        )
        if not ClientPortalAccess.objects.filter(
            client=client, user=client_user, is_active=True
        ).exists():
            grant_portal_access(client=client, user=client_user, granted_by=admin)

        matter = Matter.objects.filter(organization=organization, title=firm["matter"]).first()
        if matter is None:
            matter = create_matter(
                organization=organization,
                created_by=admin,
                client=client,
                lead_lawyer=lawyer_membership,
                title=firm["matter"],
            )
        MatterParticipant.objects.update_or_create(
            matter=matter,
            client=client,
            defaults={"role": MatterParticipant.Role.PRIMARY_CLIENT, "is_portal_visible": True},
        )
        self._public_profile(firm, organization, lawyer)
        self._subscription(firm["key"], organization)
        return [
            ("Firm admin", firm["name"], admin.email),
            ("Lawyer", firm["name"], lawyer.email),
            ("Client", firm["name"], client_user.email),
        ]

    def _public_profile(self, firm, organization, lawyer) -> None:
        """Listed in the directory with a verified licence, so "Get matched" can find them."""
        from apps.jurisdictions.models import City, Jurisdiction
        from apps.professionals.models import (
            LegalProfessional,
            PracticeArea,
            ProfessionalCredential,
            ProfessionalType,
        )
        from apps.professionals.services import create_legal_professional, set_practice_areas
        from apps.verification.services import licence_is_valid, refresh_verification
        from apps.verification.testing import complete_identity_and_security, confirm_licence

        profile = LegalProfessional.objects.filter(
            organization=organization, user=lawyer
        ).first() or create_legal_professional(
            organization=organization,
            user=lawyer,
            professional_type=ProfessionalType.objects.get(code=firm["type"]),
            preferred_language=firm["language"],
            spoken_languages=firm["languages"],
        )
        profile.is_public_listed = True
        profile.bio = firm["bio"]
        profile.years_of_experience = 9
        profile.city = City.objects.filter(country_id=firm["country"], name=firm["city"]).first()
        profile.save()
        profile.spoken_languages.set(Language.objects.filter(code__in=firm["languages"]))
        areas = list(PracticeArea.objects.filter(code__in=firm["areas"]))
        set_practice_areas(
            legal_professional=profile,
            practice_area_ids=[area.id for area in areas],
            primary_id=next(a.id for a in areas if a.code == firm["areas"][0]),
        )
        jurisdiction = Jurisdiction.objects.get(code=firm["licence"])
        credential, _ = ProfessionalCredential.objects.get_or_create(
            legal_professional=profile,
            jurisdiction=jurisdiction,
            defaults={
                "jurisdiction_label": jurisdiction.display_name,
                "identifier": firm["bar_number"],
                "issuing_authority": "Test bar (seed data)",
            },
        )
        # The real review path: approved ID check, then a register check with its source.
        complete_identity_and_security(lawyer)
        if not licence_is_valid(credential):
            confirm_licence(credential, note="Seed data: test account")
        refresh_verification(profile, notify=False)
