"""Seeds a single realistic demo scenario exercising every Phase 5/6/7 feature end to end:
an organization with two lawyers, a client, a matter, shared/unshared documents, an
approved and a pending AI answer, a court hearing with a partially-complete prep
checklist, a confirmed and an unconfirmed (AI-suggested) deadline, and client-portal
access. Safe to re-run — it is a no-op once the demo owner account already exists.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.ai.models import SearchChunk
from apps.ai.services import approve_ai_output, ask_matter_question
from apps.clients.models import ClientPortalAccess
from apps.clients.services import create_client
from apps.court_prep.models import Deadline
from apps.court_prep.services import (
    add_preparation_item,
    create_court_event,
    create_deadline,
    set_preparation_item_complete,
)
from apps.documents.services import share_document_with_client, upload_document
from apps.jurisdictions.models import Jurisdiction
from apps.matters.models import MatterAssignment, MatterJurisdiction, MatterParticipant
from apps.matters.services import assign_member, create_matter
from apps.organizations.models import OrganizationMembership, Role, RolePermission
from apps.organizations.services import create_organization
from apps.professionals.models import PracticeArea

DEMO_PASSWORD = "DemoPass123!"
OWNER_EMAIL = "owner@justiceos.demo"
STAFF_EMAIL = "staff@justiceos.demo"
CLIENT_EMAIL = "client@justiceos.demo"


class Command(BaseCommand):
    help = "Seeds a demo organization, matter, AI answers, court prep, and client portal access."

    def handle(self, *args, **options):
        User = get_user_model()
        if User.objects.filter(email=OWNER_EMAIL).exists():
            self.stdout.write(
                self.style.WARNING(
                    f"Demo data already exists — skipping. Delete the '{OWNER_EMAIL}' "
                    "user to reseed."
                )
            )
            self._print_summary()
            return

        owner = self._create_verified_user(User, OWNER_EMAIL, "Dana", "Whitfield")
        staff_user = self._create_verified_user(User, STAFF_EMAIL, "Sam", "Ito")
        client_user = self._create_verified_user(User, CLIENT_EMAIL, "Jordan", "Ramirez")

        result = create_organization(
            owner=owner, name="Whitfield & Associates", timezone="America/Los_Angeles"
        )
        organization = result.organization
        owner_membership = result.membership

        associate_role = Role.objects.create(
            organization=organization, key="associate", name="Associate Attorney"
        )
        for role_permission in owner_membership.role.role_permissions.all():
            RolePermission.objects.get_or_create(
                role=associate_role, permission=role_permission.permission
            )
        staff_membership = OrganizationMembership.objects.create(
            organization=organization, user=staff_user, role=associate_role
        )

        client_record = create_client(
            organization=organization,
            created_by=owner,
            display_name="Jordan Ramirez",
            primary_email=client_user.email,
            primary_phone="555-0142",
        )

        matter = create_matter(
            organization=organization,
            created_by=owner,
            client=client_record,
            lead_lawyer=owner_membership,
            title="Ramirez v. Cornerstone Property Management",
            matter_type="Habitability / Landlord-Tenant",
            practice_area=PracticeArea.objects.filter(code="REAL_ESTATE").first(),
            court="Superior Court of California, County of Los Angeles",
            judge="Hon. A. Martinez",
            stage="Discovery",
            priority="HIGH",
            description=(
                "Habitability claim against landlord for unresolved mold and heating failures."
            ),
        )
        jurisdiction = Jurisdiction.objects.filter(code="US-CA").first()
        if jurisdiction:
            MatterJurisdiction.objects.get_or_create(
                matter=matter, jurisdiction=jurisdiction, defaults={"purpose": "COURT"}
            )
        MatterParticipant.objects.create(
            matter=matter, client=client_record, role="PRIMARY_CLIENT", is_portal_visible=True
        )
        assign_member(
            matter=matter,
            membership=staff_membership,
            assignment_role=MatterAssignment.AssignmentRole.ASSIGNED_LAWYER,
            assigned_by=owner,
        )

        shared_document = upload_document(
            organization=organization,
            matter=matter,
            uploaded_by=owner,
            title="Residential Lease Agreement",
            original_filename="lease-agreement.txt",
            content_type="text/plain",
            content=(
                b"RESIDENTIAL LEASE AGREEMENT\n\nSection 4.2 Habitability: Landlord shall "
                b"maintain heating and plumbing systems in good working order at all times."
            ),
            category="CONTRACTS",
            classification="CONFIDENTIAL",
        )
        share_document_with_client(document=shared_document, client=client_record, shared_by=owner)

        upload_document(
            organization=organization,
            matter=matter,
            uploaded_by=owner,
            title="Internal Litigation Strategy Memo",
            original_filename="strategy-memo.txt",
            content_type="text/plain",
            content=b"Confidential attorney work product: settlement range and strategy.",
            category="CORRESPONDENCE",
            classification="PRIVILEGED",
        )  # deliberately not shared, to demo portal isolation

        lease_version = shared_document.versions.first()
        SearchChunk.objects.create(
            organization=organization,
            matter=matter,
            document=shared_document,
            document_version=lease_version,
            page_number=1,
            section="Section 4.2 Habitability",
            chunk_text_reference=f"documents/{lease_version.id}#p1-s4.2",
            classification=shared_document.classification,
        )
        approved_output = ask_matter_question(
            membership=owner_membership,
            matter=matter,
            user=owner,
            query="Does the lease establish a landlord duty to maintain heating and plumbing?",
        )
        approve_ai_output(
            output=approved_output,
            decided_by=owner,
            decision="APPROVED",
            notes="Confirmed against Section 4.2 of the lease.",
        )
        ask_matter_question(
            membership=owner_membership,
            matter=matter,
            user=staff_user,
            query="Summarize open discovery requests for this matter.",
        )  # left NEEDS_REVIEW on purpose, to demo the pending-approval UI

        hearing = create_court_event(
            organization=organization,
            matter=matter,
            created_by=owner,
            event_type="HEARING",
            scheduled_at=timezone.now() + timedelta(days=14),
            location="Courtroom 4B",
            notes="Case management conference.",
        )
        add_preparation_item(
            preparation=hearing.preparation,
            item_type="DOCUMENT",
            description="File signed lease agreement",
            document=shared_document,
        )
        add_preparation_item(
            preparation=hearing.preparation,
            item_type="WITNESS",
            description="Confirm client availability to testify",
        )
        task_item = add_preparation_item(
            preparation=hearing.preparation,
            item_type="TASK",
            description="Serve discovery responses",
        )
        set_preparation_item_complete(item=task_item, is_complete=True)

        create_deadline(
            organization=organization,
            matter=matter,
            created_by=owner,
            title="Respond to defendant's discovery requests",
            due_at=timezone.now() + timedelta(days=20),
            source=Deadline.Source.MANUAL,
            court_event=hearing,
        )
        create_deadline(
            organization=organization,
            matter=matter,
            created_by=owner,
            title="Possible statute-of-limitations deadline (needs attorney confirmation)",
            due_at=timezone.now() + timedelta(days=90),
            source=Deadline.Source.AI_SUGGESTED,
        )  # left unconfirmed on purpose, to demo the deadline-approval action

        ClientPortalAccess.objects.create(
            organization=organization,
            client=client_record,
            user=client_user,
            is_active=True,
            accepted_at=timezone.now(),
        )

        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self._print_summary()

    def _create_verified_user(self, User, email: str, first_name: str, last_name: str):
        user = User.objects.create_user(
            email, DEMO_PASSWORD, first_name=first_name, last_name=last_name
        )
        user.is_email_verified = True
        user.save(update_fields=["is_email_verified"])
        return user

    def _print_summary(self) -> None:
        self.stdout.write("")
        self.stdout.write("Frontend:  http://localhost:3000")
        self.stdout.write("API docs:  http://localhost:8000/api/docs/")
        self.stdout.write("")
        self.stdout.write(f"Firm owner (full access):      {OWNER_EMAIL}  / {DEMO_PASSWORD}")
        self.stdout.write(f"Associate (assigned lawyer):    {STAFF_EMAIL}  / {DEMO_PASSWORD}")
        self.stdout.write(f"Client portal user:             {CLIENT_EMAIL} / {DEMO_PASSWORD}")
