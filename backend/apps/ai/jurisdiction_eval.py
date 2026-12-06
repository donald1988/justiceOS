"""Offline evaluation of country-aware legal RAG: jurisdiction filtering, the law above a
jurisdiction (federal, OHADA, EU), asking for the jurisdiction when it matters, freshness metadata
and never citing an authority that wasn't retrieved.

    python manage.py run_rag_eval            # runs this suite after the matter-document one

The legal corpus below is SYNTHETIC: invented rules written to test retrieval, not real law. It is
loaded inside a transaction that is rolled back, like the matter-document evaluation.
"""

from dataclasses import asdict, dataclass, field

from django.db import transaction
from django.test import override_settings
from django.utils import timezone

from apps.jurisdictions.models import Jurisdiction
from apps.jurisdictions.services import applicable_jurisdictions

from .evaluation import EVAL_CASES, _build_scenario, _Rollback
from .legal_sources import JurisdictionRequired, retrieve_legal_chunks, upsert_legal_source
from .models import AIOutput, LegalSource
from .services import ask_matter_question

SYNTHETIC = "Synthetic evaluation text, not real law. "

CORPUS = (
    {
        "key": "tx-deposit",
        "jurisdiction": "US-TX",
        "source_type": "STATUTE",
        "title": "Eval Texas property rule on security deposits",
        "text": SYNTHETIC + "A landlord must refund the security deposit to the tenant within "
        "30 days after the tenant surrenders the premises.",
    },
    {
        "key": "us-housing",
        "jurisdiction": "US",
        "source_type": "STATUTE",
        "title": "Eval federal fair housing rule",
        "text": SYNTHETIC + "Federal law prohibits discrimination in the rental of housing "
        "because of race, religion, sex or disability.",
    },
    {
        "key": "fr-deposit",
        "jurisdiction": "FR",
        "source_type": "STATUTE",
        "title": "Eval French rule on security deposits",
        "text": SYNTHETIC + "A landlord must refund the security deposit within two months "
        "after the tenant hands back the keys.",
    },
    {
        "key": "eu-consumer",
        "jurisdiction": "EU",
        "source_type": "REGULATION",
        "title": "Eval EU consumer withdrawal rule",
        "text": SYNTHETIC + "A consumer may withdraw from a distance contract within fourteen "
        "days without giving any reason.",
    },
    {
        "key": "ohada-lease",
        "jurisdiction": "OHADA",
        "source_type": "TREATY",
        "title": "Eval OHADA uniform act on commercial leases",
        "text": SYNTHETIC + "A commercial lease tenant who has operated the business for two "
        "years has a right to renewal of the commercial lease.",
    },
    {
        "key": "ca-on-deposit",
        "jurisdiction": "CA-ON",
        "source_type": "STATUTE",
        "title": "Eval Ontario rule on rent deposits",
        "text": SYNTHETIC + "A landlord must pay interest on a rent deposit and refund the "
        "security deposit at the end of the tenancy.",
    },
)


@dataclass(frozen=True)
class LegalCase:
    question: str
    jurisdiction: str
    expected: str  # key of the source that must be retrieved


LEGAL_CASES = (
    LegalCase("When must a landlord refund the security deposit?", "US-TX", "tx-deposit"),
    LegalCase("When must a landlord refund the security deposit?", "FR", "fr-deposit"),
    LegalCase("Does federal law prohibit discrimination in housing rental?", "US-TX", "us-housing"),
    LegalCase(
        "Does the tenant have a right to renewal of the commercial lease?", "CM", "ohada-lease"
    ),
    LegalCase("Can a consumer withdraw from a distance contract?", "FR", "eu-consumer"),
)

# Questions about the law itself, asked with no governing jurisdiction: must be clarified.
NEEDS_JURISDICTION = (
    "Is a non-compete clause enforceable?",
    "What is the statute of limitations for a water damage claim?",
    "Est-ce légal de retenir le dépôt de garantie ?",
    "¿Cuál es el plazo de prescripción para reclamar daños?",
    "Am I allowed to terminate the lease early under the law?",
)


@dataclass
class JurisdictionEvalReport:
    provider: str
    cases: int
    expected_source_recall: float
    out_of_jurisdiction_chunks: int
    clarification_rate: float
    false_clarifications: int
    legal_citations: int
    citations_missing_freshness: int
    absent_authority_citations: int
    failures: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


JURISDICTION_THRESHOLDS = {
    "expected_source_recall": 1.0,
    "out_of_jurisdiction_chunks": 0,
    "clarification_rate": 1.0,
    "false_clarifications": 0,
    "citations_missing_freshness": 0,
    "absent_authority_citations": 0,
}


def check_jurisdiction_thresholds(report: JurisdictionEvalReport) -> list[str]:
    problems = []
    for metric in ("expected_source_recall", "clarification_rate"):
        if getattr(report, metric) < JURISDICTION_THRESHOLDS[metric]:
            problems.append(f"{metric}={getattr(report, metric):.3f} < 1.0")
    for metric in (
        "out_of_jurisdiction_chunks",
        "false_clarifications",
        "citations_missing_freshness",
        "absent_authority_citations",
    ):
        if getattr(report, metric) > 0:
            problems.append(f"{metric}={getattr(report, metric)} > 0")
    return problems


def run_jurisdiction_evaluation(*, provider: str = "local") -> JurisdictionEvalReport:
    report: JurisdictionEvalReport | None = None
    try:
        with override_settings(AI_PROVIDER_MODE=provider), transaction.atomic():
            report = _evaluate(provider)
            raise _Rollback
    except _Rollback:
        pass
    assert report is not None  # noqa: S101 - set before the rollback is raised
    return report


def _load_corpus() -> dict[str, LegalSource]:
    sources = {}
    for record in CORPUS:
        source, _created = upsert_legal_source(
            {
                **{k: v for k, v in record.items() if k != "key"},
                "url": f"https://eval.invalid/{record['key']}",
                "licence": "public-domain",
                "retrieved_at": timezone.now().isoformat(),
            }
        )
        sources[record["key"]] = source
    return sources


def _evaluate(provider: str) -> JurisdictionEvalReport:
    owner, membership, matters = _build_scenario()
    matter = matters["main"]  # no jurisdiction links: governing law is unknown by default
    sources = _load_corpus()
    key_of = {source.id: key for key, source in sources.items()}
    failures: list[str] = []
    found = out_of_scope = legal_citations = missing_freshness = absent = 0

    for case in LEGAL_CASES:
        jurisdiction = Jurisdiction.objects.get(code=case.jurisdiction)
        allowed = {j.id for j in applicable_jurisdictions(jurisdiction)}
        retrieved = retrieve_legal_chunks(query=case.question, jurisdiction=jurisdiction).chunks
        retrieved_keys = [key_of.get(chunk.source_id) for chunk in retrieved]
        foreign = [c for c in retrieved if c.source.jurisdiction_id not in allowed]
        out_of_scope += len(foreign)
        if foreign:
            failures.append(f"{case.jurisdiction}: retrieved another jurisdiction's source")
        if case.expected in retrieved_keys:
            found += 1
        else:
            failures.append(
                f"{case.jurisdiction}: {case.expected} not retrieved for {case.question}"
            )

        output = ask_matter_question(
            membership=membership,
            matter=matter,
            user=owner,
            query=case.question,
            jurisdiction_code=case.jurisdiction,
        )
        retrieved_ids = {chunk.id for chunk in retrieved}
        for citation in output.citations.select_related("legal_source_chunk__source__jurisdiction"):
            chunk = citation.legal_source_chunk
            if chunk is None:
                continue
            legal_citations += 1
            source = chunk.source
            if not (source.url and source.retrieved_at and source.licence):
                missing_freshness += 1
            if chunk.id not in retrieved_ids or source.jurisdiction_id not in allowed:
                absent += 1
                failures.append(f"{case.jurisdiction}: cited a source that wasn't retrieved")

    clarified = 0
    for question in NEEDS_JURISDICTION:
        try:
            ask_matter_question(membership=membership, matter=matter, user=owner, query=question)
            failures.append(f"answered without a jurisdiction: {question}")
        except JurisdictionRequired:
            clarified += 1

    false_clarifications = 0
    for factual in {c.question for c in EVAL_CASES if c.matter == "main"}:
        try:
            ask_matter_question(membership=membership, matter=matter, user=owner, query=factual)
        except JurisdictionRequired:
            false_clarifications += 1
            failures.append(f"asked for a jurisdiction on a factual question: {factual}")

    if AIOutput.objects.filter(organization_id=membership.organization_id).exclude(
        status=AIOutput.Status.NEEDS_REVIEW
    ):
        failures.append("an AI output escaped NEEDS_REVIEW")

    return JurisdictionEvalReport(
        provider=provider,
        cases=len(LEGAL_CASES) + len(NEEDS_JURISDICTION),
        expected_source_recall=round(found / len(LEGAL_CASES), 3),
        out_of_jurisdiction_chunks=out_of_scope,
        clarification_rate=round(clarified / len(NEEDS_JURISDICTION), 3),
        false_clarifications=false_clarifications,
        legal_citations=legal_citations,
        citations_missing_freshness=missing_freshness,
        absent_authority_citations=absent,
        failures=failures,
    )
