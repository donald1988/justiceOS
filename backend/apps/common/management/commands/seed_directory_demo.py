"""Seeds a broad spread of law firms, lawyers, and clients across every US state so the
public directory (state/category/specialization search) has realistic results to browse.

Separate from `seed_demo_data` (one curated, deep scenario for the core workflow demo):
this one is wide and shallow, purely for exercising directory search/filtering. Safe to
re-run — it is a no-op once any @directory-demo.justiceos.local user already exists.
"""

import random
import uuid

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from apps.accounts.models import UserProfile
from apps.clients.services import create_client
from apps.jurisdictions.models import Jurisdiction
from apps.matters.models import Matter
from apps.matters.services import create_matter
from apps.organizations.services import create_organization
from apps.professionals.models import PracticeArea, ProfessionalType
from apps.professionals.services import (
    create_legal_professional,
    set_practice_areas,
    update_profile_fields,
)

DEMO_PASSWORD = "DirectoryDemo123!"  # noqa: S105 - documented local demo login
DEMO_EMAIL_DOMAIN = "directory-demo.justiceos.local"

FIRST_NAMES = [
    "James",
    "Maria",
    "Robert",
    "Linda",
    "Michael",
    "Patricia",
    "David",
    "Jennifer",
    "William",
    "Elizabeth",
    "Richard",
    "Susan",
    "Joseph",
    "Jessica",
    "Thomas",
    "Sarah",
    "Charles",
    "Karen",
    "Daniel",
    "Nancy",
    "Matthew",
    "Lisa",
    "Anthony",
    "Betty",
    "Mark",
    "Sandra",
    "Paul",
    "Ashley",
    "Steven",
    "Dorothy",
    "Andrew",
    "Kimberly",
    "Kenneth",
    "Emily",
    "George",
    "Donna",
    "Edward",
    "Michelle",
    "Brian",
    "Carol",
    "Priya",
    "Wei",
    "Fatima",
    "Carlos",
    "Yuki",
    "Amara",
    "Hassan",
    "Elena",
    "Raj",
    "Sofia",
    "Kwame",
    "Mei",
    "Omar",
    "Ingrid",
    "Diego",
    "Noor",
]

LAST_NAMES = [
    "Smith",
    "Johnson",
    "Williams",
    "Brown",
    "Jones",
    "Garcia",
    "Miller",
    "Davis",
    "Rodriguez",
    "Martinez",
    "Hernandez",
    "Lopez",
    "Gonzalez",
    "Wilson",
    "Anderson",
    "Thomas",
    "Taylor",
    "Moore",
    "Jackson",
    "Martin",
    "Lee",
    "Perez",
    "Thompson",
    "White",
    "Harris",
    "Sanchez",
    "Clark",
    "Ramirez",
    "Lewis",
    "Robinson",
    "Walker",
    "Young",
    "Allen",
    "King",
    "Wright",
    "Scott",
    "Torres",
    "Nguyen",
    "Hill",
    "Flores",
    "Patel",
    "Kim",
    "Chen",
    "Okafor",
    "Khan",
    "Mensah",
    "Ivanov",
    "Haddad",
    "Singh",
]

FIRM_SUFFIXES = [
    "& Associates",
    "Law Group",
    "Legal",
    "& Partners",
    "Law Office",
    "Attorneys at Law",
    "Law Firm",
    "& Co. Legal",
    "Legal Group",
    "Law Partners",
]

BIO_TEMPLATES = [
    "Focused on practical, client-first {area} representation for {years} years.",
    "Helping individuals and businesses navigate {area} matters for over {years} years.",
    "{years} years of experience resolving {area} disputes efficiently and transparently.",
    "Dedicated {area} practice built on clear communication and {years} years in the field.",
]

OPPOSING_PARTIES = [
    "Cornerstone Property Management",
    "Metro Holdings LLC",
    "Apex Industries",
    "Riverside Associates",
    "National Bank Corp",
    "Horizon Insurance Co.",
    "Summit Partners LLC",
    "Oakwood Management",
    "Pinnacle Logistics",
    "Ironclad Manufacturing",
    "Birchwood Realty",
    "Crestline Group",
]

MATTER_STAGES = ["Intake", "Discovery", "Negotiation", "Pre-Trial", "Trial Prep", "Settlement"]

MATTER_DESCRIPTION_TEMPLATES = [
    "{area} matter on behalf of {client}, currently in the {stage} stage.",
    "Representing {client} in a {area} dispute against {opposing}.",
    "{area} representation for {client}; opposing party is {opposing}.",
]

# One representative city per state/DC, used as the public_location shown in the directory.
STATE_CITIES = {
    "US-AL": "Birmingham, AL",
    "US-AK": "Anchorage, AK",
    "US-AZ": "Phoenix, AZ",
    "US-AR": "Little Rock, AR",
    "US-CA": "Los Angeles, CA",
    "US-CO": "Denver, CO",
    "US-CT": "Hartford, CT",
    "US-DE": "Wilmington, DE",
    "US-DC": "Washington, DC",
    "US-FL": "Miami, FL",
    "US-GA": "Atlanta, GA",
    "US-HI": "Honolulu, HI",
    "US-ID": "Boise, ID",
    "US-IL": "Chicago, IL",
    "US-IN": "Indianapolis, IN",
    "US-IA": "Des Moines, IA",
    "US-KS": "Wichita, KS",
    "US-KY": "Louisville, KY",
    "US-LA": "New Orleans, LA",
    "US-ME": "Portland, ME",
    "US-MD": "Baltimore, MD",
    "US-MA": "Boston, MA",
    "US-MI": "Detroit, MI",
    "US-MN": "Minneapolis, MN",
    "US-MS": "Jackson, MS",
    "US-MO": "St. Louis, MO",
    "US-MT": "Billings, MT",
    "US-NE": "Omaha, NE",
    "US-NV": "Las Vegas, NV",
    "US-NH": "Manchester, NH",
    "US-NJ": "Newark, NJ",
    "US-NM": "Albuquerque, NM",
    "US-NY": "New York, NY",
    "US-NC": "Charlotte, NC",
    "US-ND": "Fargo, ND",
    "US-OH": "Columbus, OH",
    "US-OK": "Oklahoma City, OK",
    "US-OR": "Portland, OR",
    "US-PA": "Philadelphia, PA",
    "US-RI": "Providence, RI",
    "US-SC": "Charleston, SC",
    "US-SD": "Sioux Falls, SD",
    "US-TN": "Nashville, TN",
    "US-TX": "Houston, TX",
    "US-UT": "Salt Lake City, UT",
    "US-VT": "Burlington, VT",
    "US-VA": "Richmond, VA",
    "US-WA": "Seattle, WA",
    "US-WV": "Charleston, WV",
    "US-WI": "Milwaukee, WI",
    "US-WY": "Cheyenne, WY",
}


class Command(BaseCommand):
    help = "Seeds law firms, lawyers, and clients across every US state for directory search."

    def add_arguments(self, parser):
        parser.add_argument("--min-per-state", type=int, default=5)
        parser.add_argument("--max-per-state", type=int, default=8)
        parser.add_argument("--clients-per-firm", type=int, default=2)
        parser.add_argument("--matters-per-firm", type=int, default=5)
        parser.add_argument("--seed", type=int, default=42)

    def handle(self, *args, **options):
        User = get_user_model()
        if User.objects.filter(email__endswith=f"@{DEMO_EMAIL_DOMAIN}").exists():
            self.stdout.write(
                self.style.WARNING(
                    f"Directory demo data already exists — skipping. Delete users ending in "
                    f"@{DEMO_EMAIL_DOMAIN} to reseed."
                )
            )
            return

        rng = random.Random(options["seed"])  # noqa: S311 - reproducible demo data, not security
        states = list(
            Jurisdiction.objects.filter(parent__code="US", is_active=True).exclude(code="US-FED")
        )
        attorney_types = list(ProfessionalType.objects.filter(category="ATTORNEY"))
        practice_areas = list(PracticeArea.objects.filter(is_active=True))
        if not states or not attorney_types or not practice_areas:
            self.stdout.write(
                self.style.ERROR(
                    "Reference data (states/professional types/practice areas) missing."
                )
            )
            return

        firm_count = 0
        client_count = 0
        matter_count = 0
        used_emails: set[str] = set()

        def unique_email(first: str, last: str) -> str:
            while True:
                candidate = f"{first}.{last}.{uuid.uuid4().hex[:6]}@{DEMO_EMAIL_DOMAIN}".lower()
                if candidate not in used_emails:
                    used_emails.add(candidate)
                    return candidate

        for state in states:
            city = STATE_CITIES.get(state.code, state.display_name)
            count = rng.randint(options["min_per_state"], options["max_per_state"])
            for _ in range(count):
                first_name = rng.choice(FIRST_NAMES)
                last_name = rng.choice(LAST_NAMES)
                firm_name = f"{last_name} {rng.choice(FIRM_SUFFIXES)}"

                owner = User.objects.create_user(
                    email=unique_email(first_name, last_name),
                    password=DEMO_PASSWORD,
                    first_name=first_name,
                    last_name=last_name,
                )
                owner.is_email_verified = True
                owner.save(update_fields=["is_email_verified"])
                UserProfile.objects.create(user=owner, display_name=f"{first_name} {last_name}")

                result = create_organization(
                    owner=owner, name=firm_name, timezone="America/New_York"
                )
                organization = result.organization

                professional_type = rng.choice(attorney_types)
                profile = create_legal_professional(
                    organization=organization, user=owner, professional_type=professional_type
                )
                chosen_areas = rng.sample(
                    practice_areas, k=min(rng.randint(1, 3), len(practice_areas))
                )
                set_practice_areas(
                    legal_professional=profile,
                    practice_area_ids=[area.id for area in chosen_areas],
                    primary_id=chosen_areas[0].id,
                )
                years = rng.randint(2, 30)
                update_profile_fields(
                    legal_professional=profile,
                    display_title=professional_type.display_name,
                    bio=rng.choice(BIO_TEMPLATES).format(
                        area=chosen_areas[0].display_name.lower(), years=years
                    ),
                    years_of_experience=years,
                    public_location=city,
                    is_public_listed=True,
                    default_jurisdiction=state,
                )

                firm_clients = []
                for _ in range(options["clients_per_firm"]):
                    client_first = rng.choice(FIRST_NAMES)
                    client_last = rng.choice(LAST_NAMES)
                    client = create_client(
                        organization=organization,
                        created_by=owner,
                        display_name=f"{client_first} {client_last}",
                        primary_email=unique_email(client_first, client_last).replace(
                            DEMO_EMAIL_DOMAIN, "example.com"
                        ),
                        primary_phone=f"555-{rng.randint(1000, 9999)}",
                    )
                    firm_clients.append(client)
                    client_count += 1

                court = f"Superior Court of {state.display_name}"
                for i in range(options["matters_per_firm"]):
                    client = firm_clients[i % len(firm_clients)]
                    area = chosen_areas[i % len(chosen_areas)]
                    opposing = rng.choice(OPPOSING_PARTIES)
                    stage = rng.choice(MATTER_STAGES)
                    create_matter(
                        organization=organization,
                        created_by=owner,
                        client=client,
                        lead_lawyer=result.membership,
                        title=f"{client.display_name.split()[-1]} v. {opposing}",
                        matter_type=area.display_name,
                        practice_area=area,
                        court=court,
                        judge=f"Hon. {rng.choice(LAST_NAMES)}",
                        stage=stage,
                        priority=rng.choice([choice[0] for choice in Matter.Priority.choices]),
                        description=rng.choice(MATTER_DESCRIPTION_TEMPLATES).format(
                            area=area.display_name,
                            client=client.display_name,
                            opposing=opposing,
                            stage=stage,
                        ),
                    )
                    matter_count += 1

                firm_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {firm_count} firms/lawyers, {client_count} clients, and "
                f"{matter_count} matters across {len(states)} states."
            )
        )
        self.stdout.write(f"Demo lawyer password for all seeded firms: {DEMO_PASSWORD}")
