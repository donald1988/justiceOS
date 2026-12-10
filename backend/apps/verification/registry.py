"""Plug-in point for automated register lookups.

Most bars and law societies only offer a public search page, so the default is a human
reviewer (CredentialCheck.Method.REGISTRY_SEARCH). Where an authority offers an API or a data
feed, write an adapter and register it for that jurisdiction code:

    class TexasBarLookup:
        def lookup(self, credential) -> LookupResult | None: ...

    register_provider("US-TX", TexasBarLookup())

Monitoring then re-checks those licences on its own. Returning None means "could not tell":
the licence falls back to a human re-check, it is never approved or rejected by a failure.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class LookupResult:
    outcome: str  # CredentialCheck.Outcome
    practicing_status: str  # ProfessionalCredential.PracticingStatus
    name_matches: bool
    authority: str
    source_reference: str
    disciplinary_notes: str = ""


class RegistryLookup(Protocol):
    def lookup(self, credential) -> LookupResult | None: ...


_PROVIDERS: dict[str, RegistryLookup] = {}


def register_provider(jurisdiction_code: str, provider: RegistryLookup) -> None:
    _PROVIDERS[jurisdiction_code] = provider


def provider_for(jurisdiction) -> RegistryLookup | None:
    current = jurisdiction
    while current is not None:
        provider = _PROVIDERS.get(current.code)
        if provider is not None:
            return provider
        current = current.parent
    return None
