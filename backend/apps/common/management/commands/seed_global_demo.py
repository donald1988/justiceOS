# ruff: noqa: E501 - long human-readable demo strings
"""Seeds international demo data for global expansion and scheduling.

What it creates, in every country that can open a workspace (Available/Beta):
- law firms and solo practices, with local names, cities, professions (avocat, notaire,
  solicitor, barrister, advocate…), spoken and working languages and currency;
- clients (local and cross-border) with their own country and communication language;
- matters with a court date and a deadline, so the calendar feed has legal events;
- scheduling profiles accepting online bookings, with Teams/Zoom/Meet links, phone or office;
- tasks (manual and delegated), auto-planned into focus blocks, plus a few meetings;
- real online consultation bookings from demo client accounts, which also create the
  automatic conflict-check / prep / follow-up tasks; one cancelled booking;
- waitlist entries for countries that are not open yet.

Separate from `seed_directory_demo` (US directory breadth) and `seed_demo_data`. Safe to re-run:
it is a no-op once any @global-demo.justiceos.local user exists. Emails are suppressed while
seeding.
"""

import random
import unicodedata
from datetime import timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.services import register_user
from apps.clients.services import create_client
from apps.court_prep.models import CourtEvent, Deadline
from apps.jurisdictions.models import Country
from apps.jurisdictions.services import get_language, join_waitlist
from apps.matters.services import create_matter
from apps.organizations.models import Organization, OrganizationMembership, Role
from apps.organizations.services import create_organization
from apps.professionals.models import PracticeArea, ProfessionalCredential, ProfessionalType
from apps.professionals.services import (
    create_legal_professional,
    set_practice_areas,
    update_profile_fields,
)
from apps.scheduling.availability import bookable_slots
from apps.scheduling.models import CalendarEvent, SchedulingProfile, Task
from apps.scheduling.services import (
    auto_plan_tasks,
    book_consultation,
    cancel_booking,
    create_event,
    create_task,
    get_or_create_scheduling_profile,
)
from apps.verification.testing import complete_identity_and_security, confirm_licence

DEMO_DOMAIN = "global-demo.justiceos.local"
DEMO_PASSWORD = "GlobalDemo-2026!"  # noqa: S105 - documented demo credential

# (country, city, firm, first, last, profession, practice areas, spoken, working, ui_lang,
#  locations offered, bio)
FIRMS = [
    (
        "CM",
        "Douala",
        "Cabinet Ngono & Associés",
        "Brigitte",
        "Ngono",
        "ADVOCATE",
        ["COMMERCIAL", "CIVIL_LITIGATION"],
        ["fr", "en"],
        ["fr", "en"],
        "fr",
        ["ZOOM", "GOOGLE_MEET", "PHONE", "IN_PERSON"],
        "Avocate au Barreau du Cameroun, spécialisée en droit OHADA des sociétés et en contentieux commercial.",
    ),
    (
        "CM",
        "Yaoundé",
        "Étude Notariale Mbarga",
        "Joseph",
        "Mbarga",
        "NOTARY",
        ["REAL_ESTATE", "ESTATE_PLANNING"],
        ["fr", "en"],
        ["fr", "en"],
        "fr",
        ["PHONE", "IN_PERSON", "TEAMS"],
        "Notaire à Yaoundé : actes immobiliers, successions et constitution de sociétés OHADA.",
    ),
    (
        "CM",
        "Bamenda",
        "Tanyi Chambers",
        "Esther",
        "Tanyi",
        "ADVOCATE",
        ["FAMILY_LAW", "HUMAN_RIGHTS"],
        ["en", "fr"],
        ["en", "fr"],
        "en",
        ["ZOOM", "PHONE"],
        "Common-law advocate in the North-West region, focused on family law and human rights.",
    ),
    (
        "SN",
        "Dakar",
        "Cabinet Diop Avocats",
        "Mamadou",
        "Diop",
        "CORPORATE_ATTORNEY",
        ["CORPORATE", "BANKING_FINANCE"],
        ["fr", "wo"],
        ["fr"],
        "fr",
        ["ZOOM", "TEAMS", "PHONE"],
        "Avocat d'affaires à Dakar : investissements, banque et droit OHADA.",
    ),
    (
        "CI",
        "Abidjan",
        "Kouassi & Partenaires",
        "Aya",
        "Kouassi",
        "EMPLOYMENT_ATTORNEY",
        ["EMPLOYMENT", "COMMERCIAL"],
        ["fr"],
        ["fr"],
        "fr",
        ["GOOGLE_MEET", "PHONE", "IN_PERSON"],
        "Droit du travail et relations sociales pour les entreprises de la zone UEMOA.",
    ),
    (
        "FR",
        "Paris",
        "Lefèvre Avocats",
        "Camille",
        "Lefèvre",
        "CORPORATE_ATTORNEY",
        ["CORPORATE", "ARBITRATION"],
        ["fr", "en"],
        ["fr", "en"],
        "fr",
        ["TEAMS", "ZOOM", "IN_PERSON"],
        "Avocate au Barreau de Paris, fusions-acquisitions et arbitrage international.",
    ),
    (
        "FR",
        "Lyon",
        "Office Notarial Bernard",
        "Julien",
        "Bernard",
        "NOTARY",
        ["REAL_ESTATE", "ESTATE_PLANNING"],
        ["fr"],
        ["fr"],
        "fr",
        ["PHONE", "IN_PERSON"],
        "Notaire à Lyon : ventes immobilières, donations et successions.",
    ),
    (
        "BE",
        "Bruxelles",
        "Janssens & Dubois",
        "Sofie",
        "Janssens",
        "IMMIGRATION_ATTORNEY",
        ["IMMIGRATION", "ADMINISTRATIVE"],
        ["nl", "fr", "en"],
        ["fr", "nl"],
        "fr",
        ["ZOOM", "TEAMS", "PHONE"],
        "Avocate / advocaat à Bruxelles en droit des étrangers et droit administratif.",
    ),
    (
        "CH",
        "Genève",
        "Étude Favre",
        "Luc",
        "Favre",
        "TAX_ATTORNEY",
        ["TAX", "BANKING_FINANCE"],
        ["fr", "de", "en"],
        ["fr", "de"],
        "fr",
        ["TEAMS", "IN_PERSON"],
        "Fiscalité internationale et gestion de patrimoine à Genève.",
    ),
    (
        "LU",
        "Luxembourg",
        "Weber Avocats",
        "Anne",
        "Weber",
        "CORPORATE_ATTORNEY",
        ["CORPORATE", "BANKING_FINANCE"],
        ["fr", "de", "en"],
        ["fr", "de"],
        "fr",
        ["TEAMS", "ZOOM"],
        "Fonds d'investissement et droit bancaire au Luxembourg.",
    ),
    (
        "CA",
        "Montréal",
        "Tremblay Avocats",
        "Isabelle",
        "Tremblay",
        "FAMILY_LAW_ATTORNEY",
        ["FAMILY_LAW", "ESTATE_PLANNING"],
        ["fr", "en"],
        ["fr", "en"],
        "fr",
        ["ZOOM", "GOOGLE_MEET", "PHONE"],
        "Avocate au Barreau du Québec en droit de la famille et successions.",
    ),
    (
        "CA",
        "Toronto",
        "Singh Litigation LLP",
        "Arjun",
        "Singh",
        "CIVIL_LITIGATION_ATTORNEY",
        ["CIVIL_LITIGATION", "PERSONAL_INJURY"],
        ["en", "fr"],
        ["en"],
        "en",
        ["ZOOM", "TEAMS", "PHONE"],
        "Ontario litigator handling commercial disputes and personal injury claims.",
    ),
    (
        "GB",
        "London",
        "Hughes & Clarke Solicitors",
        "Oliver",
        "Hughes",
        "SOLICITOR",
        ["CORPORATE", "EMPLOYMENT"],
        ["en"],
        ["en"],
        "en",
        ["TEAMS", "ZOOM", "IN_PERSON"],
        "Solicitor advising founders and SMEs on company and employment law.",
    ),
    (
        "GB",
        "London",
        "Okonkwo Chambers",
        "Adaeze",
        "Okonkwo",
        "BARRISTER",
        ["CRIMINAL_DEFENSE", "HUMAN_RIGHTS"],
        ["en"],
        ["en"],
        "en",
        ["TEAMS", "PHONE"],
        "Barrister practising in criminal defence and public law.",
    ),
    (
        "IE",
        "Dublin",
        "Murphy Solicitors",
        "Siobhán",
        "Murphy",
        "SOLICITOR",
        ["REAL_ESTATE", "FAMILY_LAW"],
        ["en", "ga"],
        ["en"],
        "en",
        ["ZOOM", "PHONE", "IN_PERSON"],
        "Conveyancing and family law solicitor in Dublin.",
    ),
    (
        "NG",
        "Lagos",
        "Adeyemi & Co.",
        "Tunde",
        "Adeyemi",
        "CORPORATE_ATTORNEY",
        ["CORPORATE", "INTELLECTUAL_PROPERTY"],
        ["en"],
        ["en"],
        "en",
        ["ZOOM", "GOOGLE_MEET", "PHONE"],
        "Barrister and solicitor advising tech start-ups on company and IP law.",
    ),
    (
        "GH",
        "Accra",
        "Mensah Legal",
        "Akosua",
        "Mensah",
        "REAL_ESTATE_ATTORNEY",
        ["REAL_ESTATE", "COMMERCIAL"],
        ["en"],
        ["en"],
        "en",
        ["GOOGLE_MEET", "PHONE", "IN_PERSON"],
        "Land title, property transactions and commercial contracts in Ghana.",
    ),
    (
        "KE",
        "Nairobi",
        "Otieno Advocates",
        "Brian",
        "Otieno",
        "ADVOCATE",
        ["EMPLOYMENT", "CIVIL_LITIGATION"],
        ["en", "sw"],
        ["en", "sw"],
        "en",
        ["ZOOM", "GOOGLE_MEET", "PHONE"],
        "Advocate of the High Court of Kenya: employment and commercial litigation.",
    ),
    (
        "ZA",
        "Johannesburg",
        "Nkosi Attorneys",
        "Thandi",
        "Nkosi",
        "ADVOCATE",
        ["CRIMINAL_DEFENSE", "HUMAN_RIGHTS"],
        ["en", "zu", "af"],
        ["en"],
        "en",
        ["TEAMS", "PHONE", "IN_PERSON"],
        "Advocate in Johannesburg focusing on criminal and constitutional matters.",
    ),
    (
        "MX",
        "Ciudad de México",
        "Hernández Abogados",
        "Lucía",
        "Hernández",
        "IMMIGRATION_ATTORNEY",
        ["IMMIGRATION", "FAMILY_LAW"],
        ["es", "en"],
        ["es", "en"],
        "es",
        ["ZOOM", "GOOGLE_MEET", "PHONE"],
        "Abogada en migración y derecho familiar, con clientes en México y EE. UU.",
    ),
    (
        "ES",
        "Madrid",
        "García & Ruiz Abogados",
        "Javier",
        "García",
        "CIVIL_LITIGATION_ATTORNEY",
        ["CIVIL_LITIGATION", "COMMERCIAL"],
        ["es", "en"],
        ["es"],
        "es",
        ["TEAMS", "IN_PERSON", "PHONE"],
        "Abogado litigante en Madrid: contratos, responsabilidad civil y derecho mercantil.",
    ),
    (
        "AU",
        "Sydney",
        "Walker Barristers",
        "Emma",
        "Walker",
        "BARRISTER",
        ["CRIMINAL_DEFENSE", "CIVIL_LITIGATION"],
        ["en"],
        ["en"],
        "en",
        ["ZOOM", "PHONE"],
        "Barrister at the NSW Bar appearing in criminal and civil trials.",
    ),
    (
        "NZ",
        "Auckland",
        "Tane & Taylor",
        "Aroha",
        "Tane",
        "SOLICITOR",
        ["ESTATE_PLANNING", "REAL_ESTATE"],
        ["en"],
        ["en"],
        "en",
        ["ZOOM", "GOOGLE_MEET", "IN_PERSON"],
        "Wills, trusts and property law in Auckland.",
    ),
    (
        "US",
        "New York",
        "Rivera Immigration Law",
        "Carlos",
        "Rivera",
        "IMMIGRATION_ATTORNEY",
        ["IMMIGRATION", "EMPLOYMENT"],
        ["en", "es"],
        ["en", "es"],
        "en",
        ["ZOOM", "TEAMS", "GOOGLE_MEET", "PHONE"],
        "Bilingual immigration attorney: family petitions, work visas and naturalization.",
    ),
]

# Per country: (local client names, an associate (first, last) for delegated tasks)
CLIENT_NAMES = {
    "fr": ["Société Atangana SARL", "Marie Essomba", "Paul Kamga", "Fatou Ndiaye", "Hélène Martin"],
    "en": ["Northwind Ltd", "Grace Thompson", "Daniel Mwangi", "Chloe Evans", "Kwame Boateng"],
    "es": ["Grupo Ortega S.A.", "Ana Morales", "Diego Romero", "Valeria Cruz", "Pablo Navarro"],
}

MATTER_TITLES = {
    "fr": [
        "Litige commercial — recouvrement de créances",
        "Constitution de SARL",
        "Bail commercial",
    ],
    "en": ["Breach of contract claim", "Shareholder agreement", "Employment dispute"],
    "es": [
        "Reclamación por incumplimiento de contrato",
        "Constitución de sociedad",
        "Arrendamiento",
    ],
}

TASK_TEMPLATES = {
    "fr": [
        ("Rédiger les conclusions", "URGENT", 120, 1),
        ("Relire le projet de statuts", "HIGH", 60, 2),
        ("Appeler le greffe du tribunal", "MEDIUM", 15, 1),
        ("Préparer la note d'honoraires", "MEDIUM", 30, 4),
        ("Mettre à jour la veille juridique OHADA", "LOW", 45, None),
    ],
    "en": [
        ("Draft skeleton argument", "URGENT", 120, 1),
        ("Review share purchase agreement", "HIGH", 60, 2),
        ("Call court registry about listing", "MEDIUM", 15, 1),
        ("Prepare fee estimate", "MEDIUM", 30, 4),
        ("Update precedent bank", "LOW", 45, None),
    ],
    "es": [
        ("Redactar escrito de demanda", "URGENT", 120, 1),
        ("Revisar contrato de compraventa", "HIGH", 60, 2),
        ("Llamar al juzgado", "MEDIUM", 15, 1),
        ("Preparar presupuesto de honorarios", "MEDIUM", 30, 4),
        ("Actualizar base de jurisprudencia", "LOW", 45, None),
    ],
}

# Demo client accounts that book consultations: (first, last, country, language, timezone)
BOOKERS = [
    ("Claire", "Abena", "CM", "fr", "Africa/Douala"),
    ("Michael", "Brown", "US", "en", "America/New_York"),
    ("Sofía", "López", "MX", "es", "America/Mexico_City"),
    ("Yann", "Moreau", "FR", "fr", "Europe/Paris"),
]

WAITLIST = [
    ("DE", "Kanzlei Schneider", "LAW_FIRM", "de"),
    ("BR", "Silva Advogados", "LAW_FIRM", "pt"),
    ("MA", "Cabinet Benali", "LAW_FIRM", "fr"),
    ("JP", "Tanaka Law Office", "INDIVIDUAL", "en"),
    ("IN", "Sharma & Associates", "LAW_FIRM", "en"),
    ("DE", "Rechtsanwältin Weber", "INDIVIDUAL", "de"),
]

LINKS = {
    "teams_link": "https://teams.microsoft.com/l/meetup-join/demo-{slug}",
    "zoom_link": "https://zoom.us/my/demo{slug}",
    "google_meet_link": "https://meet.google.com/demo-{slug}",
}


def _email(first: str, last: str, suffix: str = "") -> str:
    ascii_name = f"{first}.{last}{suffix}".lower()
    # Strip accents (é -> e) rather than dropping the letter.
    decomposed = unicodedata.normalize("NFKD", ascii_name)
    ascii_name = decomposed.encode("ascii", "ignore").decode() or "user"
    return f"{ascii_name.replace(' ', '')}@{DEMO_DOMAIN}"


class Command(BaseCommand):
    help = "Seeds international firms, clients, schedules, tasks and bookings for demos."

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=7)

    def handle(self, *args, **options):
        User = get_user_model()
        if User.objects.filter(email__endswith=f"@{DEMO_DOMAIN}").exists():
            self.stdout.write(
                self.style.WARNING(
                    f"Global demo data already exists — skipping. Delete users ending in "
                    f"@{DEMO_DOMAIN} to reseed."
                )
            )
            return
        if not Country.objects.filter(code="CM").exists():
            self.stdout.write(
                self.style.ERROR("Country reference data missing: run migrate first.")
            )
            return

        # No emails or Celery calls for fake demo addresses.
        with patch("apps.common.services.dispatch_task"), transaction.atomic():
            stats = self._seed(random.Random(options["seed"]))  # noqa: S311 - demo data

        self.stdout.write(self.style.SUCCESS("Global demo data created:"))
        for label, value in stats.items():
            self.stdout.write(f"  {label}: {value}")
        self.stdout.write(f"\nAll demo accounts use the password: {DEMO_PASSWORD}")
        self.stdout.write("Try, for example:")
        self.stdout.write(f"  Lawyer (fr, Cameroon): {_email('Brigitte', 'Ngono')}")
        self.stdout.write(f"  Lawyer (en, UK):       {_email('Oliver', 'Hughes')}")
        self.stdout.write(f"  Lawyer (es, Mexico):   {_email('Lucía', 'Hernández')}")
        self.stdout.write(f"  Client (fr):           {_email('Claire', 'Abena')}")

    def _seed(self, rng: random.Random) -> dict:
        User = get_user_model()
        stats = {
            key: 0
            for key in (
                "firms",
                "lawyers",
                "verified credentials",
                "clients",
                "matters",
                "court events",
                "deadlines",
                "tasks",
                "focus blocks",
                "meetings",
                "bookings",
                "waitlist entries",
            )
        }
        areas = {area.code: area for area in PracticeArea.objects.all()}
        hosts = []

        for row in FIRMS:
            (
                country,
                city,
                firm_name,
                first,
                last,
                profession,
                area_codes,
                spoken,
                working,
                ui_lang,
                locations,
                bio,
            ) = row
            owner, _ = register_user(
                email=_email(first, last),
                password=DEMO_PASSWORD,
                first_name=first,
                last_name=last,
                country=country,
                language=ui_lang,
            )
            User.objects.filter(id=owner.id).update(is_email_verified=True)
            is_solo = rng.random() < 0.35
            result = create_organization(
                owner=owner,
                name=firm_name,
                organization_type=(
                    Organization.OrganizationType.INDIVIDUAL
                    if is_solo
                    else Organization.OrganizationType.LAW_FIRM
                ),
                country=country,
                default_language=working[0],
                working_languages=working,
            )
            organization, membership = result.organization, result.membership
            stats["firms"] += 1

            professional = create_legal_professional(
                organization=organization,
                user=owner,
                professional_type=ProfessionalType.objects.get(code=profession),
                preferred_language=ui_lang,
                spoken_languages=spoken,
            )
            chosen = [areas[code] for code in area_codes if code in areas]
            if chosen:
                set_practice_areas(
                    legal_professional=professional,
                    practice_area_ids=[area.id for area in chosen],
                    primary_id=chosen[0].id,
                )
            years = rng.randint(4, 28)
            update_profile_fields(
                legal_professional=professional,
                display_title=Country.objects.get(code=country).professional_title,
                bio=bio,
                years_of_experience=years,
                public_location=city,
                is_public_listed=True,
            )
            stats["lawyers"] += 1

            # A credential claim per lawyer; most are already reviewed so the directory
            # shows a realistic mix of verified and pending listings (demo data only).
            home = Country.objects.get(code=country)
            verified = rng.random() < 0.7
            credential = ProfessionalCredential.objects.create(
                legal_professional=professional,
                credential_type=ProfessionalCredential.CredentialType.BAR_ADMISSION,
                jurisdiction_label=home.english_name,
                issuing_authority=home.bar_authority,
                identifier=f"DEMO-{country}-{rng.randint(10000, 99999)}",
            )
            if verified:
                # The real review path (ID check, register check), so demo lawyers carry the
                # same records a reviewer would have produced.
                complete_identity_and_security(professional.user)
                confirm_licence(credential, note="Demo data")
            stats["verified credentials"] += int(verified)

            # Online booking with a realistic mix of meeting options and settings.
            profile = get_or_create_scheduling_profile(membership)
            slug = f"{last.lower()[:8]}".encode("ascii", "ignore").decode() or "firm"
            links = {
                field: template.format(slug=slug)
                for field, template in LINKS.items()
                if rng.random() < 0.8  # some links missing -> "send link" task on booking
            }
            SchedulingProfile.objects.filter(id=profile.id).update(
                accepts_online_booking=True,
                offered_locations=locations,
                consultation_minutes=rng.choice([30, 30, 45, 60]),
                buffer_minutes=rng.choice([10, 15]),
                minimum_notice_hours=rng.choice([4, 12, 24]),
                office_address=f"{rng.randint(1, 120)} {city} — {firm_name}",
                **links,
            )

            # Associate for delegated work (firms only).
            associate = None
            if not is_solo:
                associate_first = rng.choice(["Paul", "Nadia", "Sam", "Inès", "Leo", "Amara"])
                associate_user, _ = register_user(
                    email=_email(associate_first, last, ".assoc"),
                    password=DEMO_PASSWORD,
                    first_name=associate_first,
                    last_name=f"{last} (associate)",
                    country=country,
                    language=ui_lang,
                )
                associate = OrganizationMembership.objects.create(
                    organization=organization,
                    user=associate_user,
                    role=Role.objects.get(organization=organization, key="attorney"),
                )
                stats["lawyers"] += 1

            # Clients: mostly local, one cross-border client in another language.
            names = CLIENT_NAMES.get(ui_lang, CLIENT_NAMES["en"])
            clients = []
            for index, name in enumerate(rng.sample(names, k=3)):
                cross_border = index == 2
                clients.append(
                    create_client(
                        organization=organization,
                        created_by=owner,
                        display_name=name,
                        primary_email=_email(name.split()[0], "client", f".{slug}{index}"),
                        primary_phone=Country.objects.get(code=country).calling_code
                        + f" {rng.randint(600000000, 699999999)}",
                        country="US" if cross_border and country != "US" else "",
                        preferred_language="en" if cross_border else "",
                    )
                )
                stats["clients"] += 1

            # A matter with a court date and a deadline -> legal events on the calendar.
            matter = create_matter(
                organization=organization,
                created_by=owner,
                client=clients[0],
                lead_lawyer=membership,
                title=rng.choice(MATTER_TITLES.get(ui_lang, MATTER_TITLES["en"])),
            )
            stats["matters"] += 1
            now = timezone.now()
            CourtEvent.objects.create(
                organization=organization,
                matter=matter,
                scheduled_at=(now + timedelta(days=rng.randint(3, 12))).replace(
                    minute=0, second=0, microsecond=0
                ),
                location=f"Tribunal / Court — {city}",
                created_by=owner,
            )
            stats["court events"] += 1
            Deadline.objects.create(
                organization=organization,
                matter=matter,
                title=f"{matter.title} — filing deadline",
                due_at=now + timedelta(days=rng.randint(2, 9)),
                created_by=owner,
            )
            stats["deadlines"] += 1

            # Tasks: manual, linked to the matter, one delegated to the associate.
            templates = TASK_TEMPLATES.get(ui_lang, TASK_TEMPLATES["en"])
            for index, (title, priority, minutes, due_days) in enumerate(templates):
                create_task(
                    membership=membership,
                    user=owner,
                    assignee=associate if associate and index == 3 else None,
                    title=title,
                    priority=priority,
                    estimated_minutes=minutes,
                    due_at=now + timedelta(days=due_days) if due_days else None,
                    matter=matter if index < 2 else None,
                )
                stats["tasks"] += 1
            done = Task.objects.filter(assignee=membership).order_by("created_at").last()
            if done:
                Task.objects.filter(id=done.id).update(status=Task.Status.DONE, completed_at=now)

            # A couple of meetings.
            team_meeting = {"fr": "Réunion d'équipe", "es": "Reunión de equipo"}.get(
                ui_lang, "Team meeting"
            )
            for offset, title, kind in (
                (1, team_meeting, CalendarEvent.Kind.MEETING),
                (2, "Client call", CalendarEvent.Kind.MEETING),
            ):
                start = (now + timedelta(days=offset)).replace(
                    hour=0, minute=0, second=0, microsecond=0
                )
                local = start.astimezone(ZoneInfo(organization.timezone)).replace(
                    hour=10 + offset * 2, minute=0
                )
                create_event(
                    membership=membership,
                    user=owner,
                    title=title,
                    kind=kind,
                    start_at=local,
                    end_at=local + timedelta(minutes=45),
                    location_type=rng.choice(locations),
                    location_detail="",
                )
                stats["meetings"] += 1

            planned = auto_plan_tasks(membership=membership, user=owner, days=7)
            stats["focus blocks"] += len(planned.scheduled)
            hosts.append((professional, membership))

        # Client accounts booking real slots (creates the automatic prep tasks too).
        bookers = []
        for first, last, country, language, _tz in BOOKERS:
            user, _ = register_user(
                email=_email(first, last),
                password=DEMO_PASSWORD,
                first_name=first,
                last_name=last,
                country=country,
                language=language,
            )
            User.objects.filter(id=user.id).update(is_email_verified=True)
            bookers.append((user, _tz))

        bookings = []
        for index, (professional, membership) in enumerate(hosts):
            if index % 2:  # about half the lawyers get a booking
                continue
            professional.refresh_from_db()
            if professional.verification_status != "VERIFIED":
                continue  # unverified lawyers cannot take bookings
            user, client_tz = bookers[index % len(bookers)]
            profile = SchedulingProfile.objects.prefetch_related("windows").get(
                membership=membership
            )
            start_day = timezone.now().astimezone(ZoneInfo(profile.timezone)).date()
            slots = bookable_slots(profile, start_day, 14)
            if not slots:
                continue
            slot = slots[min(len(slots) - 1, rng.randint(0, 6))]
            location = profile.offered_locations[index % len(profile.offered_locations)]
            booking = book_consultation(
                professional=professional,
                requested_by=user,
                start_at=slot,
                location_type=location,
                name=f"{user.first_name} {user.last_name}",
                phone="+237 690 000 000" if location == "PHONE" else "",
                message="Demo consultation request — please review my situation.",
                client_timezone=client_tz,
            )
            bookings.append(booking)
            stats["bookings"] += 1
        if bookings:
            cancel_booking(
                booking=bookings[-1], cancelled_by=bookings[-1].requested_by, reason="Demo"
            )

        for country, org_name, org_type, language in WAITLIST:
            _, created = join_waitlist(
                country=Country.objects.get(code=country),
                email=_email(org_name.split()[0], country.lower(), ".waitlist"),
                organization_name=org_name,
                organization_type=org_type,
                language=get_language(language),
            )
            stats["waitlist entries"] += int(created)

        stats["tasks"] = Task.objects.filter(
            organization__in=[m.organization for _, m in hosts]
        ).count()
        return stats
