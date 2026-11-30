"""Conflict-of-interest screening for incoming inquiries.

Deterministic name matching inside one firm — never across firms. It surfaces records a
professional must look at before taking on a prospect; it does not decide anything, and a clean
result is not a clearance (names can be spelled differently, and the firm's knowledge outside
JusticeOS is not visible here).

Sources searched (all scoped to the inquiry's organization):
- the firm's clients, with their roles on matters (a client recorded as an opposing party is
  still a `Client` row with role OPPOSING_PARTY);
- people named as "other parties" in the firm's other inquiries;
- prospects of the firm's other inquiries.
"""

import re
import unicodedata
from dataclasses import asdict, dataclass, field

from apps.clients.models import Client

from .models import DirectoryInquiry

# Legal-form suffixes ignored when comparing organization names.
_ENTITY_SUFFIXES = frozenset(
    {
        "inc", "incorporated", "llc", "llp", "lp", "ltd", "limited", "plc", "corp",
        "corporation", "co", "company", "gmbh", "ag", "sa", "sas", "sarl", "srl", "bv", "nv",
        "spa", "pty", "pte", "oy", "ab", "as", "the",
    }
)  # fmt: skip
_NON_WORD = re.compile(r"[^\w\s]")
MAX_NAMES = 10


def normalize_tokens(name: str) -> frozenset[str]:
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    words = _NON_WORD.sub(" ", ascii_only.casefold()).split()
    return frozenset(word for word in words if word not in _ENTITY_SUFFIXES)


def names_match(left: str, right: str) -> bool:
    """Equal token sets, or one multi-word name contained in the other ("Maria Lopez" vs
    "Maria Elena Lopez"). Single words only match exactly, to keep first names from
    flagging everyone."""
    a, b = normalize_tokens(left), normalize_tokens(right)
    if not a or not b:
        return False
    if a == b:
        return True
    smaller, larger = (a, b) if len(a) <= len(b) else (b, a)
    return len(smaller) >= 2 and smaller <= larger


@dataclass
class ConflictHit:
    searched_name: str
    searched_as: str  # "prospect" | "other_party"
    matched_name: str
    source: str  # "client" | "inquiry_other_party" | "inquiry_prospect"
    severity: str  # "conflict" (needs review) | "info" (e.g. a returning client)
    explanation: str
    matter_roles: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _candidate_clients(organization_id, name: str):
    tokens = sorted(normalize_tokens(name), key=len, reverse=True)
    if not tokens:
        return Client.objects.none()
    # DB prefilter on the most distinctive token; exact matching happens in Python.
    return (
        Client.objects.filter(organization_id=organization_id, display_name__icontains=tokens[0])
        .prefetch_related("matter_participations__matter", "matters")
        .order_by("display_name")[:200]
    )


def _roles(client: Client) -> list[dict]:
    """Matters where the client is the matter's own client, plus explicit participations."""
    roles = {
        matter.id: {
            "matter_title": matter.title,
            "role": "PRIMARY_CLIENT",
            "matter_status": matter.status,
        }
        for matter in client.matters.all()
    }
    for participation in client.matter_participations.all():
        roles[participation.matter_id] = {
            "matter_title": participation.matter.title,
            "role": participation.role,
            "matter_status": participation.matter.status,
        }
    return list(roles.values())


def screen_inquiry(inquiry: DirectoryInquiry) -> list[ConflictHit]:
    hits: list[ConflictHit] = []
    searches = [(inquiry.name, "prospect")] + [
        (name, "other_party") for name in (inquiry.other_parties or [])[:MAX_NAMES]
    ]
    others = list(
        DirectoryInquiry.objects.filter(organization_id=inquiry.organization_id)
        .exclude(pk=inquiry.pk)
        .only("id", "name", "other_parties", "created_at")[:500]
    )

    for name, searched_as in searches:
        if not normalize_tokens(name):
            continue
        for client in _candidate_clients(inquiry.organization_id, name):
            if not names_match(name, client.display_name):
                continue
            roles = _roles(client)
            adverse_roles = {role["role"] for role in roles} - {"PRIMARY_CLIENT"}
            if searched_as == "other_party":
                severity, why = (
                    "conflict",
                    (
                        "A party the prospect is involved with is already one of the firm's "
                        "clients or matter participants."
                    ),
                )
            elif adverse_roles:
                severity, why = (
                    "conflict",
                    (
                        "The prospect matches someone recorded on a matter in a non-client role "
                        "(for example an opposing party)."
                    ),
                )
            else:
                severity, why = "info", "The prospect may already be a client of the firm."
            hits.append(
                ConflictHit(name, searched_as, client.display_name, "client", severity, why, roles)
            )

        for other in others:
            if searched_as == "prospect":
                for party in other.other_parties or []:
                    if names_match(name, party):
                        hits.append(
                            ConflictHit(
                                name,
                                searched_as,
                                party,
                                "inquiry_other_party",
                                "conflict",
                                f"Named as another party in an inquiry from {other.name}.",
                            )
                        )
            elif names_match(name, other.name):
                hits.append(
                    ConflictHit(
                        name,
                        searched_as,
                        other.name,
                        "inquiry_prospect",
                        "conflict",
                        "This party has also contacted the firm as a prospective client.",
                    )
                )
    return hits


def blocking_hits(hits: list[ConflictHit]) -> list[ConflictHit]:
    return [hit for hit in hits if hit.severity == "conflict"]
