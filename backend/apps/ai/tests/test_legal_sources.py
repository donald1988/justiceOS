"""Country-aware legal AI (discovery phase G7): licensed legal-source corpus, retrieval limited to
the governing jurisdiction and the law above it, and asking for the jurisdiction when needed."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.ai.claude import _build_user_content
from apps.ai.jurisdiction_eval import check_jurisdiction_thresholds, run_jurisdiction_evaluation
from apps.ai.legal_sources import (
    JurisdictionRequired,
    is_jurisdiction_dependent,
    retrieve_legal_chunks,
    upsert_legal_source,
)
from apps.ai.models import AIExecution, AIOutput, LegalSource, SourceCitation
from apps.ai.providers import AIGenerationRequest
from apps.ai.services import ask_matter_question
from apps.ai.tests.test_ai_security import _activate, _authenticated_client, _matter_with_chunk
from apps.jurisdictions.models import Jurisdiction
from apps.jurisdictions.services import applicable_jurisdictions
from apps.matters.models import MatterJurisdiction
from apps.organizations.services import create_organization

DEPOSIT_QUESTION = "What does the law say about refunding the security deposit?"


def _source(code: str, text: str, **extra) -> LegalSource:
    source, _created = upsert_legal_source(
        {
            "jurisdiction": code,
            "source_type": "STATUTE",
            "title": f"{code} test rule",
            "url": f"https://example.org/{code}/{abs(hash(text))}",
            "licence": "public-domain",
            "retrieved_at": "2026-11-30T10:00:00Z",
            "text": text,
            **extra,
        }
    )
    return source


@pytest.fixture
def firm():
    owner = get_user_model().objects.create_user("g7-owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="G7 Firm", timezone="UTC")
    matter, _chunk = _matter_with_chunk(result.organization, owner, result.membership)
    return owner, result, matter


def _codes(jurisdictions) -> list[str]:
    return [j.code for j in jurisdictions]


@pytest.mark.django_db
def test_applicable_jurisdictions_add_the_law_above() -> None:
    assert _codes(applicable_jurisdictions(Jurisdiction.objects.get(code="US-TX"))) == [
        "US-TX",
        "US",
    ]
    cameroon = _codes(applicable_jurisdictions(Jurisdiction.objects.get(code="CM")))
    assert cameroon[0] == "CM" and {"OHADA", "CEMAC"} <= set(cameroon)
    assert "EU" in _codes(applicable_jurisdictions(Jurisdiction.objects.get(code="FR")))
    assert "EU" not in _codes(applicable_jurisdictions(Jurisdiction.objects.get(code="US")))


@pytest.mark.django_db
def test_only_openly_licensed_sources_are_accepted() -> None:
    with pytest.raises(ValidationError, match="licence"):
        _source("US-TX", "Some rule.", licence="all-rights-reserved")
    with pytest.raises(ValidationError, match="jurisdiction"):
        _source("XX-NOPE", "Some rule.")
    assert not LegalSource.objects.exists()


@pytest.mark.django_db
def test_reimport_with_changed_text_keeps_old_chunks_for_past_citations() -> None:
    source = _source("US-TX", "A landlord must refund the security deposit within 30 days.")
    first = list(source.chunks.values_list("id", flat=True))
    upsert_legal_source(
        {
            "jurisdiction": "US-TX",
            "source_type": "STATUTE",
            "title": source.title,
            "url": source.url,
            "licence": "public-domain",
            "retrieved_at": "2026-12-01T10:00:00Z",
            "text": "A landlord must refund the security deposit within 45 days.",
        }
    )
    source.refresh_from_db()
    assert LegalSource.objects.count() == 1
    assert not source.chunks.filter(id__in=first, is_current=True).exists()
    assert source.chunks.filter(is_current=True).count() == 1
    # Same text again: nothing re-indexed.
    from apps.ai.legal_sources import index_legal_source

    assert index_legal_source(source) == 0


@pytest.mark.django_db
def test_retrieval_never_returns_another_jurisdictions_law() -> None:
    _source("FR", "A landlord must refund the security deposit within two months.")
    texas = _source("US-TX", "A landlord must refund the security deposit within 30 days.")
    chunks = retrieve_legal_chunks(
        query="refund the security deposit", jurisdiction=Jurisdiction.objects.get(code="US-TX")
    ).chunks
    assert [chunk.source_id for chunk in chunks] == [texas.id]
    assert not retrieve_legal_chunks(
        query="refund the security deposit", jurisdiction=Jurisdiction.objects.get(code="CA-ON")
    ).chunks


@pytest.mark.parametrize(
    ("question", "dependent"),
    [
        ("Is this non-compete clause enforceable?", True),
        ("What is the statute of limitations?", True),
        ("Est-ce légal de garder le dépôt ?", True),
        ("¿Cuál es el plazo de prescripción?", True),
        ("What is the monthly rent under the lease?", False),
        ("When is the mediation scheduled?", False),
        ("Who is the lawyer for the other side?", False),
    ],
)
def test_jurisdiction_dependence_detection(question: str, dependent: bool) -> None:
    assert is_jurisdiction_dependent(question) is dependent


@pytest.mark.django_db
def test_law_question_without_governing_jurisdiction_is_clarified_not_answered(firm) -> None:
    owner, result, matter = firm
    with pytest.raises(JurisdictionRequired):
        ask_matter_question(
            membership=result.membership, matter=matter, user=owner, query=DEPOSIT_QUESTION
        )
    assert not AIExecution.objects.exists()  # nothing was sent to a model
    # A question about the matter's own documents doesn't need one.
    output = ask_matter_question(
        membership=result.membership, matter=matter, user=owner, query="What did the parties agree?"
    )
    assert output.execution.jurisdiction is None


@pytest.mark.django_db
@override_settings(AI_PROVIDER_MODE="local")
def test_governing_law_link_is_used_and_legal_sources_are_cited_with_freshness(firm) -> None:
    owner, result, matter = firm
    federal = _source("US", "Federal law covers housing discrimination, not deposits.")
    texas = _source("US-TX", "A landlord must refund the security deposit within 30 days.")
    france = _source("FR", "A landlord must refund the security deposit within two months.")
    MatterJurisdiction.objects.create(
        matter=matter,
        jurisdiction=Jurisdiction.objects.get(code="US-TX"),
        purpose=MatterJurisdiction.Purpose.GOVERNING_LAW,
    )

    output = ask_matter_question(
        membership=result.membership, matter=matter, user=owner, query=DEPOSIT_QUESTION
    )

    assert output.execution.jurisdiction.code == "US-TX"
    legal = [c for c in output.citations.all() if c.legal_source_chunk_id]
    cited = {c.legal_source_chunk.source_id for c in legal}
    assert texas.id in cited and cited <= {texas.id, federal.id}  # Texas + the law above it
    assert france.id not in cited
    assert "30 days" in output.content
    assert "two months" not in output.content
    assert output.status == AIOutput.Status.NEEDS_REVIEW


@pytest.mark.django_db
def test_citation_must_point_to_exactly_one_source(firm) -> None:
    owner, result, matter = firm
    output = ask_matter_question(
        membership=result.membership, matter=matter, user=owner, query="What did the parties agree?"
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        SourceCitation.objects.create(output=output)


def test_claude_prompt_states_jurisdiction_and_marks_legal_sources() -> None:
    content = _build_user_content(
        AIGenerationRequest(
            prompt="When is the deposit due back?",
            context_chunks=["matter text", "statute text"],
            context_titles=["Lease.pdf", "Tex. rule — Texas, statute, text retrieved 2026-11-30"],
            jurisdiction_context="Texas (with United States law)",
            legal_source_count=1,
        )
    )
    assert content[0]["title"] == "Source 1: Lease.pdf"
    assert content[1]["title"].startswith("Source 2: Public legal source: Tex. rule")
    assert content[-1]["text"].startswith("Governing jurisdiction: Texas (with United States law)")
    unspecified = _build_user_content(AIGenerationRequest(prompt="Q", context_chunks=["x"]))
    assert "Governing jurisdiction: not specified." in unspecified[-1]["text"]


@pytest.mark.django_db
@override_settings(AI_PROVIDER_MODE="local")
def test_ask_api_returns_409_with_options_then_answers_with_a_jurisdiction(firm) -> None:
    owner, result, matter = firm
    _source("US-TX", "A landlord must refund the security deposit within 30 days.")
    api = _authenticated_client(owner)
    _activate(api, result.organization.id)
    url = reverse("ai-matter-ask", args=[matter.id])

    response = api.post(url, {"query": DEPOSIT_QUESTION}, format="json")
    assert response.status_code == 409
    assert response.json()["code"] == "jurisdiction_required"
    assert response.json()["options"]  # something to choose from

    response = api.post(url, {"query": DEPOSIT_QUESTION, "jurisdiction": "XX"}, format="json")
    assert response.status_code == 400

    response = api.post(url, {"query": DEPOSIT_QUESTION, "jurisdiction": "us-tx"}, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["jurisdiction_code"] == "US-TX"
    legal = [c for c in body["citations"] if c["kind"] == "legal_source"]
    assert legal and legal[0]["legal_source"]["retrieved_at"].startswith("2026-11-30")
    assert legal[0]["legal_source"]["licence"] == "public-domain"

    listed = api.get(reverse("ai-matter-outputs", args=[matter.id])).json()
    assert listed[0]["jurisdiction_name"]


@pytest.mark.django_db
def test_jurisdiction_endpoint_reports_current_and_options_and_hides_other_firms(firm) -> None:
    owner, result, matter = firm
    MatterJurisdiction.objects.create(
        matter=matter,
        jurisdiction=Jurisdiction.objects.get(code="US-TX"),
        purpose=MatterJurisdiction.Purpose.GOVERNING_LAW,
    )
    api = _authenticated_client(owner)
    _activate(api, result.organization.id)
    body = api.get(reverse("ai-matter-jurisdiction", args=[matter.id])).json()
    assert body["current"]["code"] == "US-TX"
    codes = {option["code"] for option in body["options"]}
    assert "US-TX" in codes and "FR" not in codes
    assert not any(option["level"] == "SUPRANATIONAL" for option in body["options"])

    stranger = get_user_model().objects.create_user("g7-other@example.com", "Strong-password-2026")
    other = create_organization(owner=stranger, name="Other", timezone="UTC")
    other_api = _authenticated_client(stranger)
    _activate(other_api, other.organization.id)
    assert other_api.get(reverse("ai-matter-jurisdiction", args=[matter.id])).status_code == 404


@pytest.mark.django_db
def test_import_command_is_all_or_nothing_and_supports_dry_run(tmp_path) -> None:
    good = {
        "jurisdiction": "FR",
        "source_type": "STATUTE",
        "title": "Rule",
        "url": "https://example.org/fr/1",
        "licence": "etalab-2.0",
        "retrieved_at": timezone.now().isoformat(),
        "text": "Some rule text.",
        "language": "fr",
    }
    path = tmp_path / "sources.json"
    path.write_text(json.dumps([good]), encoding="utf-8")
    call_command("import_legal_sources", str(path), "--dry-run")
    assert not LegalSource.objects.exists()

    path.write_text(
        json.dumps([good, {**good, "url": "https://example.org/fr/2", "licence": "proprietary"}]),
        encoding="utf-8",
    )
    with pytest.raises(CommandError, match="Record 2"):
        call_command("import_legal_sources", str(path))
    assert not LegalSource.objects.exists()

    path.write_text(json.dumps([good]), encoding="utf-8")
    call_command("import_legal_sources", str(path))
    assert LegalSource.objects.get().language == "fr"


@pytest.mark.django_db
def test_jurisdiction_evaluation_meets_thresholds_and_leaves_no_data() -> None:
    report = run_jurisdiction_evaluation(provider="local")
    assert check_jurisdiction_thresholds(report) == [], report.failures
    assert report.legal_citations > 0
    assert not LegalSource.objects.exists()
    assert not AIExecution.objects.exists()
