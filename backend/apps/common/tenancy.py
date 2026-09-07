from dataclasses import dataclass
from uuid import UUID

from django.db import models


@dataclass(frozen=True)
class TenantScope:
    organization_id: UUID
    membership_id: UUID
    user_id: UUID


class TenantQuerySet(models.QuerySet):
    def for_organization(self, organization_id: UUID):
        return self.filter(organization_id=organization_id)
