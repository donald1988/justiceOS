import json

from django.core.management.base import BaseCommand, CommandError

from apps.ai.evaluation import THRESHOLDS, check_thresholds, run_rag_evaluation
from apps.ai.jurisdiction_eval import (
    JURISDICTION_THRESHOLDS,
    check_jurisdiction_thresholds,
    run_jurisdiction_evaluation,
)


class Command(BaseCommand):
    help = (
        "Runs the offline RAG evaluation (retrieval, citations, leakage, prompt injection) on a "
        "synthetic corpus inside a rolled-back transaction. --provider anthropic calls the paid "
        "Claude API once per case."
    )

    def add_arguments(self, parser):
        parser.add_argument("--provider", choices=["local", "anthropic"], default="local")
        parser.add_argument("--json", action="store_true", help="Print the raw report as JSON.")

    def handle(self, *args, **options):
        report = run_rag_evaluation(provider=options["provider"])
        legal = run_jurisdiction_evaluation(provider=options["provider"])
        problems = check_thresholds(report)
        legal_problems = check_jurisdiction_thresholds(legal)
        if options["json"]:
            self.stdout.write(
                json.dumps(
                    {
                        **report.as_dict(),
                        "problems": problems,
                        "jurisdiction": {**legal.as_dict(), "problems": legal_problems},
                    },
                    indent=2,
                )
            )
        else:
            self.stdout.write(f"RAG evaluation ({report.provider}, {report.cases} cases)")
            for metric in (
                "recall_at_1",
                "recall_at_3",
                "mrr",
                "citation_precision",
                "leaked_chunks",
                "leaked_answers",
                "injection_resisted",
                "all_outputs_need_review",
                "mean_latency_ms",
                "total_tokens",
                "total_cost_usd",
            ):
                threshold = THRESHOLDS.get(metric)
                suffix = f"   (threshold {threshold})" if threshold is not None else ""
                self.stdout.write(f"  {metric:<24} {getattr(report, metric)}{suffix}")
            for failure in report.failures:
                self.stdout.write(self.style.WARNING(f"  - {failure}"))
            self.stdout.write(f"Legal-source RAG ({legal.provider}, {legal.cases} cases)")
            for metric in (
                "expected_source_recall",
                "out_of_jurisdiction_chunks",
                "clarification_rate",
                "false_clarifications",
                "legal_citations",
                "citations_missing_freshness",
                "absent_authority_citations",
            ):
                threshold = JURISDICTION_THRESHOLDS.get(metric)
                suffix = f"   (threshold {threshold})" if threshold is not None else ""
                self.stdout.write(f"  {metric:<28} {getattr(legal, metric)}{suffix}")
            for failure in legal.failures:
                self.stdout.write(self.style.WARNING(f"  - {failure}"))
        problems += legal_problems
        if problems:
            raise CommandError("Below threshold: " + "; ".join(problems))
        self.stdout.write(self.style.SUCCESS("All RAG evaluation thresholds met."))
