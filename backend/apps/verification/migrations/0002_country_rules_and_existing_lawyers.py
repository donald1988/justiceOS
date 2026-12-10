"""Country rules for the registers reviewers check, and a soft landing for lawyers who were
verified before identity checks existed.

Rules follow the licensing jurisdiction. Selfies are off by default in the EU and the UK,
where comparing faces is biometric processing that needs its own legal basis; turn them on
there only once that basis is documented.
"""

from datetime import timedelta

from django.db import migrations
from django.utils import timezone

RULES = [
    {
        "code": None,
        "registry_name": "",
        "notes": "Find the lawyer in the public register of the bar, law society or ministry "
        "that issued the licence. If there is no online register, ask the issuer for written "
        "confirmation and record its reference.",
    },
    {
        "code": "US",
        "registry_name": "State bar or lawyer regulatory authority of the licensing state",
        "notes": "US licences are issued state by state: search the register of the state "
        "named on the licence, never a national list.",
    },
    {
        "code": "US-TX",
        "registry_name": "State Bar of Texas",
        "registry_url": "https://www.texasbar.com/",
        "identifier_label": "State Bar of Texas number",
        "identifier_pattern": r"\d{8}",
        "identifier_example": "24012345",
        "notes": "Use Find a Lawyer. The profile shows eligibility to practise and any public "
        "disciplinary history.",
    },
    {
        "code": "US-CA",
        "registry_name": "State Bar of California",
        "registry_url": "https://www.calbar.ca.gov/",
        "identifier_label": "State Bar of California number",
        "identifier_pattern": r"\d{1,6}",
        "identifier_example": "123456",
        "notes": "The attorney profile shows license status (Active, Inactive, Suspended...).",
    },
    {
        "code": "US-NY",
        "registry_name": "New York State Unified Court System, attorney registration",
        "registry_url": "https://www.nycourts.gov/",
        "identifier_label": "Registration number",
        "identifier_pattern": r"\d{7}",
        "identifier_example": "1234567",
    },
    {
        "code": "FR",
        "registry_name": "Conseil National des Barreaux, annuaire des avocats",
        "registry_url": "https://www.cnb.avocat.fr/",
        "identifier_label": "Barreau d'inscription",
        "requires_selfie": False,
        "notes": "Check the lawyer appears in the national directory with the bar (barreau) "
        "they named. For doubts, the bar's own ordre can confirm the inscription au tableau.",
    },
    {
        "code": "CM",
        "registry_name": "Ordre des Avocats au Barreau du Cameroun",
        "identifier_label": "Numéro d'inscription au tableau",
        "requires_good_standing": True,
        "notes": "There is no complete public online register: ask for a recent attestation "
        "d'inscription au tableau and confirm it with the Ordre before approving.",
    },
    {
        "code": "CA",
        "registry_name": "Law society of the licensing province or territory",
        "notes": "Canadian licences are issued by each provincial or territorial law society: "
        "search the register of the province named on the licence.",
    },
    {
        "code": "CA-ON",
        "registry_name": "Law Society of Ontario",
        "registry_url": "https://lso.ca/",
        "identifier_label": "LSO number",
        "notes": "Lawyer and Paralegal Directory: shows status (practising, not practising, "
        "suspended) and any restrictions.",
    },
    {
        "code": "CA-QC",
        "registry_name": "Barreau du Québec",
        "registry_url": "https://www.barreau.qc.ca/",
        "requires_selfie": False,
    },
    {
        "code": "GB",
        "registry_name": "Solicitors Regulation Authority, Solicitors Register",
        "registry_url": "https://www.sra.org.uk/",
        "identifier_label": "SRA number",
        "requires_selfie": False,
        "notes": "For barristers, check the Bar Standards Board's Barristers' Register instead.",
    },
]


def seed(apps, schema_editor):
    Rule = apps.get_model("verification", "VerificationRule")
    Jurisdiction = apps.get_model("jurisdictions", "Jurisdiction")
    for spec in RULES:
        spec = dict(spec)
        code = spec.pop("code")
        jurisdiction = Jurisdiction.objects.filter(code=code).first() if code else None
        if code and jurisdiction is None:
            continue
        Rule.objects.update_or_create(jurisdiction=jurisdiction, defaults=spec)


def protect_existing_lawyers(apps, schema_editor):
    """Lawyers whose licence staff already approved keep their status for 30 days while they
    add an ID check (and MFA where required); their licence gets a re-check under the new
    process within 90 days."""
    Profile = apps.get_model("professionals", "LegalProfessional")
    Credential = apps.get_model("professionals", "ProfessionalCredential")
    Flag = apps.get_model("verification", "VerificationFlag")
    now = timezone.now()
    today = timezone.localdate()
    verified = Credential.objects.filter(status="VERIFIED")
    verified.update(practicing_status="ACTIVE", last_checked_at=now, next_check_due=today + timedelta(days=90))
    for profile in Profile.objects.filter(credentials__status="VERIFIED").distinct():
        profile.verification_status = "VERIFIED"
        profile.verified_since = now
        profile.verification_checked_at = now
        profile.verification_grace_until = today + timedelta(days=30)
        profile.save(
            update_fields=[
                "verification_status",
                "verified_since",
                "verification_checked_at",
                "verification_grace_until",
            ]
        )
        Flag.objects.create(
            kind="LEGACY_PROFILE",
            severity="WARNING",
            user_id=profile.user_id,
            legal_professional=profile,
            detail="Licence approved before identity checks existed; ID check due within 30 days.",
        )


class Migration(migrations.Migration):
    dependencies = [
        ("verification", "0001_initial"),
        ("jurisdictions", "0009_seed_supranational_jurisdictions"),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
        migrations.RunPython(protect_existing_lawyers, migrations.RunPython.noop),
    ]
