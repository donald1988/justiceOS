"""Country-aware legal AI: the public legal-source corpus and jurisdiction handling for RAG.

Three rules, all enforced in code (the Claude prompt only reinforces them):
1. Only openly licensed texts enter the corpus (`ALLOWED_LICENCES`), each with its official URL
   and retrieval date, so every answer can show where a rule came from and how fresh it is.
2. Retrieval only ever considers sources of the matter's *governing* jurisdiction and the layers
   of law above it (Texas -> Texas + US; Cameroon -> Cameroon + OHADA + CEMAC). A client's or
   lawyer's location is never used as the governing law.
3. When no governing jurisdiction is known and the question asks about the law itself, the
   assistant asks for the jurisdiction instead of answering (`JurisdictionRequired`).
"""

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.dateparse import parse_date, parse_datetime

from apps.jurisdictions.models import Jurisdiction
from apps.jurisdictions.services import applicable_jurisdictions
from apps.matters.models import Matter, MatterJurisdiction
from apps.professionals.models import PracticeArea

from .models import ALLOWED_LICENCES, LegalSource, LegalSourceChunk
from .providers import _content_embed, _cosine_similarity

DEFAULT_MAX_LEGAL_CHUNKS = 4
# Minimum content-word similarity for a legal chunk to be worth showing the model at all.
MIN_LEGAL_SIMILARITY = 0.12


class JurisdictionRequired(Exception):
    """The question depends on which law applies, and no governing jurisdiction is known."""

    public_message = (
        "This question depends on which jurisdiction's law applies. Choose the governing "
        "jurisdiction for this matter and ask again."
    )


# --- corpus -------------------------------------------------------------------------------------


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def index_legal_source(source: LegalSource) -> int:
    """(Re)builds the current chunks of a source. Old chunks are kept but no longer current, so
    citations in past answers keep pointing at the exact text they relied on. Idempotent."""
    from .services import _split_into_chunks  # services imports this module

    if source.chunks.filter(is_current=True, content_hash=source.content_hash).exists():
        return 0
    source.chunks.filter(is_current=True).update(is_current=False)
    created = 0
    for index, (start, end) in enumerate(_split_into_chunks(source.text)):
        text = source.text[start:end].strip()
        if not text:
            continue
        LegalSourceChunk.objects.create(
            source=source,
            content_hash=source.content_hash,
            chunk_index=index,
            text=text,
            embedding=_content_embed(text),
        )
        created += 1
    return created


def _parse_when(value, field: str, *, parser, required: bool):
    if value in (None, ""):
        if required:
            raise ValidationError({field: "This field is required."})
        return None
    if isinstance(value, date | datetime):
        return value
    parsed = parser(str(value))
    if parsed is None:
        raise ValidationError({field: f"Invalid date: {value!r}."})
    return parsed


@transaction.atomic
def upsert_legal_source(data: dict) -> tuple[LegalSource, bool]:
    """Creates or updates one source from an import record (keyed by url + language) and indexes
    it. Returns (source, created). Raises ValidationError on any invalid or unlicensed record."""
    licence = str(data.get("licence", "")).strip()
    if licence not in ALLOWED_LICENCES:
        raise ValidationError(
            {"licence": f"{licence or '(missing)'} is not an allowed open licence."}
        )
    jurisdiction = Jurisdiction.objects.filter(
        code=str(data.get("jurisdiction", "")).upper(), is_active=True
    ).first()
    if jurisdiction is None:
        raise ValidationError(
            {"jurisdiction": f"Unknown jurisdiction: {data.get('jurisdiction')}."}
        )
    text = str(data.get("text", "")).strip()
    if not text:
        raise ValidationError({"text": "This field is required."})
    source_type = str(data.get("source_type", "")).upper()
    if source_type not in LegalSource.SourceType.values:
        raise ValidationError({"source_type": f"Unknown source type: {source_type}."})
    area_codes = list(data.get("practice_areas") or [])
    areas = list(PracticeArea.objects.filter(code__in=area_codes))
    if len(areas) != len(set(area_codes)):
        missing = set(area_codes) - {area.code for area in areas}
        raise ValidationError({"practice_areas": f"Unknown practice areas: {sorted(missing)}."})

    fields = {
        "jurisdiction": jurisdiction,
        "source_type": source_type,
        "title": str(data.get("title", "")).strip()[:255],
        "citation": str(data.get("citation", "")).strip()[:255],
        "publisher": str(data.get("publisher", "")).strip()[:255],
        "licence": licence,
        "effective_date": _parse_when(
            data.get("effective_date"), "effective_date", parser=parse_date, required=False
        ),
        "retrieved_at": _parse_when(
            data.get("retrieved_at"), "retrieved_at", parser=parse_datetime, required=True
        ),
        "text": text,
        "content_hash": _hash(text),
        "is_active": bool(data.get("is_active", True)),
    }
    if not fields["title"]:
        raise ValidationError({"title": "This field is required."})
    source, created = LegalSource.objects.update_or_create(
        url=str(data.get("url", "")).strip(),
        language=str(data.get("language", "en")).strip().lower()[:8] or "en",
        defaults=fields,
    )
    source.full_clean()  # url format, choices, lengths
    source.practice_areas.set(areas)
    index_legal_source(source)
    return source, created


# --- governing jurisdiction ---------------------------------------------------------------------


def resolve_governing_jurisdiction(*, matter: Matter, code: str = "") -> Jurisdiction | None:
    """An explicit choice wins; otherwise the matter's governing-law link, or its single primary
    jurisdiction. Raises ValidationError for an unknown code."""
    if code:
        jurisdiction = Jurisdiction.objects.filter(code=code.upper(), is_active=True).first()
        if jurisdiction is None:
            raise ValidationError({"jurisdiction": f"Unknown jurisdiction: {code}."})
        return jurisdiction
    links = MatterJurisdiction.objects.filter(matter=matter, is_active=True).select_related(
        "jurisdiction"
    )
    governing = [
        link.jurisdiction
        for link in links
        if link.purpose == MatterJurisdiction.Purpose.GOVERNING_LAW
    ]
    if len(governing) == 1:
        return governing[0]
    if not governing:
        primary = [
            link.jurisdiction
            for link in links
            if link.purpose == MatterJurisdiction.Purpose.PRIMARY
        ]
        if len(primary) == 1:
            return primary[0]
    return None


def jurisdiction_options(*, matter: Matter) -> list[Jurisdiction]:
    """Jurisdictions to offer when asking for the governing law: the matter's country (from its
    jurisdiction links, else the firm's country); every country when neither is known."""
    country_ids = {
        link.jurisdiction.country_id
        for link in MatterJurisdiction.objects.filter(matter=matter, is_active=True).select_related(
            "jurisdiction"
        )
        if link.jurisdiction.country_id
    }
    if not country_ids and matter.organization.country_id:
        country_ids = {matter.organization.country_id}
    options = Jurisdiction.objects.filter(is_active=True).exclude(
        level=Jurisdiction.Level.SUPRANATIONAL
    )
    if country_ids:
        options = options.filter(country_id__in=country_ids)
    else:
        options = options.filter(parent__isnull=True)
    return list(options)


# Questions about what the law *is* (as opposed to what the matter's documents say). Deliberately
# broad: asking for the jurisdiction costs the user one click, while answering under the wrong
# law can cost them their case. English, French and Spanish.
_LAW_QUESTION = re.compile(
    r"\b("
    r"laws?|legal(ly)?|illegal|lawful|unlawful|statutes?|statutory|regulations?|"
    r"limitation period|statute of limitations|case law|precedents?|jurisdictions?|"
    r"my rights|their rights|tenant rights|rights of|entitled to|allowed to|permitted to|"
    r"am i liable|is .{0,40}\b(liable|enforceable|valid|legal)|enforceable|"
    r"lois?|légal(e|es|ement)?|illégal(e|es)?|réglementation|jurisprudence|prescription|"
    r"délai de prescription|ai-je le droit|a-t-il le droit|ont-ils le droit|droit applicable|"
    r"est-ce (légal|valable)|opposable|"
    r"leyes?|ilegal|reglamento|jurisprudencia|prescripción|plazo de prescripción|"
    r"tengo derecho|derecho aplicable|es (legal|válid[oa])"
    r")\b",
    re.IGNORECASE,
)


def is_jurisdiction_dependent(query: str) -> bool:
    return bool(_LAW_QUESTION.search(query))


def describe_jurisdiction(chain: list[Jurisdiction]) -> str:
    """'Texas (with United States law)' for the prompt; never empty when chain is non-empty."""
    if not chain:
        return ""
    head, rest = chain[0], chain[1:]
    if not rest:
        return head.display_name
    return f"{head.display_name} (with {', '.join(j.display_name for j in rest)} law)"


# --- retrieval ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class LegalContext:
    jurisdiction: Jurisdiction
    chain: list[Jurisdiction]
    chunks: list[LegalSourceChunk]


def retrieve_legal_chunks(*, query: str, jurisdiction: Jurisdiction) -> LegalContext:
    """Ranks current chunks of active sources of `jurisdiction` and the law above it. Sources of
    any other jurisdiction are never candidates, so they can't reach the model."""
    chain = applicable_jurisdictions(jurisdiction)
    candidates = list(
        LegalSourceChunk.objects.filter(
            is_current=True,
            source__is_active=True,
            source__jurisdiction__in=[j.id for j in chain],
        ).select_related("source__jurisdiction")
    )
    query_vector = _content_embed(query)
    scored = sorted(
        (
            (_cosine_similarity(query_vector, chunk.embedding), chunk)
            for chunk in candidates
            if isinstance(chunk.embedding, list)
        ),
        key=lambda item: item[0],
        reverse=True,
    )
    limit = getattr(settings, "AI_MAX_LEGAL_SOURCE_CHUNKS", DEFAULT_MAX_LEGAL_CHUNKS)
    chunks = [chunk for score, chunk in scored if score >= MIN_LEGAL_SIMILARITY][:limit]
    return LegalContext(jurisdiction=jurisdiction, chain=chain, chunks=chunks)


def legal_chunk_label(chunk: LegalSourceChunk) -> str:
    """Title shown to the model and in citations, with jurisdiction and freshness."""
    source = chunk.source
    name = source.citation or source.title
    retrieved = source.retrieved_at.date().isoformat()
    return (
        f"{name} — {source.jurisdiction.display_name}, "
        f"{source.get_source_type_display().lower()}, text retrieved {retrieved}"
    )
