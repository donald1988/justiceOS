"""Which verification rule applies to a licence, and what it says about the licence number."""

import re

from apps.jurisdictions.models import Jurisdiction

from .models import VerificationRule

DEFAULT_RECHECK_DAYS = 365


def rule_for(jurisdiction: Jurisdiction | None) -> VerificationRule | None:
    """The jurisdiction's own rule, else its parent's (a US state falls back to "US"), else
    the default rule. Follows the licensing jurisdiction, never where the lawyer lives."""
    seen = set()
    current = jurisdiction
    while current is not None and current.pk not in seen:
        seen.add(current.pk)
        rule = VerificationRule.objects.filter(jurisdiction=current).first()
        if rule is not None:
            return rule
        current = current.parent
    return VerificationRule.objects.filter(jurisdiction__isnull=True).first()


def identifier_problem(rule: VerificationRule | None, identifier: str) -> str:
    """Why a licence number looks wrong for this register, or "" when it looks fine."""
    if rule is None or not rule.identifier_pattern:
        return ""
    if re.fullmatch(rule.identifier_pattern, identifier.strip()):
        return ""
    label = rule.identifier_label or "licence number"
    example = f" (for example {rule.identifier_example})" if rule.identifier_example else ""
    return f"This does not look like a {label}{example}."
