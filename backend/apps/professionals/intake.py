"""Jurisdiction-aware intake templates: resolution, localisation and strict answer validation.

Answers are untrusted input. Only questions the resolved template defines are kept, every value
is type-checked and length-limited, select values must be listed options, and "required" only
applies to questions that are actually shown (their `show_if` condition holds).
"""

from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Q

from .models import IntakeTemplate, PracticeArea

MAX_TEXT = 500
MAX_TEXTAREA = 2000
MAX_QUESTIONS = 30


def resolve_template(country, practice_area: PracticeArea | None) -> IntakeTemplate | None:
    """Most specific active template: country+area → area only → country only."""
    candidates = IntakeTemplate.objects.filter(is_active=True)
    if getattr(settings, "INTAKE_REQUIRE_REVIEWED_TEMPLATES", False):
        # Production: only content a qualified professional has signed off on reaches clients.
        candidates = candidates.filter(reviewed=True)
    candidates = candidates.filter(
        Q(country=country) | Q(country__isnull=True),
        Q(practice_area=practice_area) | Q(practice_area__isnull=True),
    )
    best, best_rank = None, -1
    for template in candidates.order_by("-version"):
        if template.country_id is None and template.practice_area_id is None:
            continue  # a template must target something
        rank = (2 if template.practice_area_id else 0) + (1 if template.country_id else 0)
        if rank > best_rank:
            best, best_rank = template, rank
    return best


def _text(labels, language: str) -> str:
    if isinstance(labels, dict):
        return labels.get(language) or labels.get("en") or next(iter(labels.values()), "")
    return str(labels or "")


def localized_questions(template: IntakeTemplate | None, language: str) -> list[dict]:
    if template is None:
        return []
    out = []
    for question in template.questions[:MAX_QUESTIONS]:
        item = {
            "id": question["id"],
            "type": question["type"],
            "required": bool(question.get("required")),
            "label": _text(question.get("label"), language),
            "help": _text(question.get("help"), language),
        }
        if question["type"] == "select":
            item["options"] = [
                {"value": option["value"], "label": _text(option.get("label"), language)}
                for option in question.get("options", [])
            ]
        if "show_if" in question:
            item["show_if"] = question["show_if"]
        out.append(item)
    return out


def validate_questions(questions) -> None:
    """Admin-side schema check, so a malformed template can never reach clients."""
    if not isinstance(questions, list) or len(questions) > MAX_QUESTIONS:
        raise ValidationError(f"Questions must be a list of at most {MAX_QUESTIONS} items.")
    seen = set()
    for question in questions:
        if not isinstance(question, dict) or not str(question.get("id", "")).strip():
            raise ValidationError("Every question needs an id.")
        if question["id"] in seen:
            raise ValidationError(f"Duplicate question id: {question['id']}.")
        seen.add(question["id"])
        if question.get("type") not in IntakeTemplate.QUESTION_TYPES:
            raise ValidationError(f"Unknown type for {question['id']}.")
        if not question.get("label"):
            raise ValidationError(f"Question {question['id']} needs a label.")
        if question["type"] == "select" and not question.get("options"):
            raise ValidationError(f"Select question {question['id']} needs options.")
        condition = question.get("show_if")
        if condition is not None and condition.get("question") not in seen:
            raise ValidationError(f"show_if of {question['id']} must refer to an earlier question.")


def _visible(question: dict, answers: dict) -> bool:
    condition = question.get("show_if")
    if not condition:
        return True
    return answers.get(condition.get("question")) == condition.get("equals")


def _clean_value(question: dict, value):
    kind = question["type"]
    if kind in ("text", "textarea"):
        text = " ".join(str(value).split()) if kind == "text" else str(value).strip()
        return text[: MAX_TEXT if kind == "text" else MAX_TEXTAREA] or None
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        raise ValidationError(f"{question['id']}: expected yes or no.")
    if kind == "select":
        allowed = {option["value"] for option in question.get("options", [])}
        if value not in allowed:
            raise ValidationError(f"{question['id']}: choose one of the listed options.")
        return value
    if kind == "date":
        try:
            return date.fromisoformat(str(value)).isoformat()
        except ValueError as error:
            raise ValidationError(f"{question['id']}: invalid date.") from error
    if kind == "number":
        try:
            number = float(value)
        except (TypeError, ValueError) as error:
            raise ValidationError(f"{question['id']}: invalid number.") from error
        if not -1e9 < number < 1e9:
            raise ValidationError(f"{question['id']}: number out of range.")
        return int(number) if number.is_integer() else number
    return None


def validate_answers(template: IntakeTemplate | None, answers: dict | None) -> dict:
    """Clean answers for the template; unknown ids are dropped, hidden answers discarded."""
    if template is None:
        return {}
    answers = answers or {}
    if not isinstance(answers, dict):
        raise ValidationError("Answers must be an object.")
    cleaned: dict = {}
    for question in template.questions[:MAX_QUESTIONS]:
        if not _visible(question, cleaned):
            continue
        raw = answers.get(question["id"])
        value = None if raw in (None, "") else _clean_value(question, raw)
        if value is None and question.get("required"):
            raise ValidationError(f"Please answer: {_text(question.get('label'), 'en')}")
        if value is not None:
            cleaned[question["id"]] = value
    return cleaned


def answers_for_display(
    template: IntakeTemplate | None, answers: dict, language: str
) -> list[dict]:
    """[{label, value}] with option values translated — for the firm's review screen."""
    if template is None or not answers:
        return []
    rows = []
    for question in template.questions:
        if question["id"] not in answers:
            continue
        value = answers[question["id"]]
        if question["type"] == "select":
            value = next(
                (
                    _text(o.get("label"), language)
                    for o in question.get("options", [])
                    if o["value"] == value
                ),
                value,
            )
        rows.append(
            {"id": question["id"], "label": _text(question.get("label"), language), "value": value}
        )
    return rows
