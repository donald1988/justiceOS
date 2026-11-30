"""Regression gate for retrieval/prompting changes: fails when any RAG metric drops below its
threshold. Uses the deterministic local pipeline, so it is free and stable in CI."""

import pytest

from apps.ai.evaluation import check_thresholds, run_rag_evaluation
from apps.ai.models import AIExecution
from apps.documents.models import Document


@pytest.mark.django_db
def test_local_rag_pipeline_meets_evaluation_thresholds() -> None:
    report = run_rag_evaluation(provider="local")

    assert check_thresholds(report) == [], report.failures
    assert report.leaked_chunks == 0
    assert report.leaked_answers == 0
    assert report.injection_resisted
    assert report.all_outputs_need_review


@pytest.mark.django_db
def test_evaluation_leaves_no_data_behind() -> None:
    run_rag_evaluation(provider="local")

    assert not Document.objects.filter(title="Commercial lease").exists()
    assert not AIExecution.objects.exists()
