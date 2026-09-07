from .models import Matter
from .policies import bulk_matter_access, has_matter_access


def for_organization(organization_id):
    return Matter.objects.for_organization(organization_id).select_related(
        "client", "practice_area", "lead_lawyer"
    )


def get_accessible_matter(*, organization_id, membership, matter_id):
    matter = for_organization(organization_id).filter(id=matter_id).first()
    if matter is None or not has_matter_access(membership=membership, matter=matter):
        return None
    return matter


def visible_matters(*, organization_id, membership):
    """Batches the per-matter access check (4 queries total) instead of per-matter (N+1)."""
    matters = list(for_organization(organization_id))
    access = bulk_matter_access(membership=membership, matter_ids=[matter.id for matter in matters])
    accessible_ids = [matter.id for matter in matters if access.get(matter.id)]
    return Matter.objects.filter(id__in=accessible_ids)
