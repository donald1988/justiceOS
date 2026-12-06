"""Turning a contract's sections + fill-in values into the exact text people sign.

Placeholders look like {{client_name}}. Built-in ones (client, firm, lawyer, matter, today) are
always available; templates declare their own (fees, dates, scope...). The rendered text is what
gets fingerprinted (SHA-256) when the contract is sent, so any later change is detectable.
"""

import hashlib
import json
import re
from datetime import date

from django.core.exceptions import ValidationError
from django.utils import timezone

PLACEHOLDER = re.compile(r"\{\{\s*([a-z][a-z0-9_]{0,40})\s*\}\}")
VARIABLE_TYPES = ("text", "textarea", "date", "money", "number")
BUILTIN_VARIABLES = {
    "client_name": {"en": "Client name", "fr": "Nom du client", "es": "Nombre del cliente"},
    "client_email": {"en": "Client email", "fr": "E-mail du client", "es": "Correo del cliente"},
    "firm_name": {"en": "Firm name", "fr": "Nom du cabinet", "es": "Nombre del despacho"},
    "lawyer_name": {"en": "Lawyer name", "fr": "Nom de l’avocat", "es": "Nombre del abogado"},
    "matter_title": {"en": "Matter", "fr": "Dossier", "es": "Asunto"},
    "today": {"en": "Today's date", "fr": "Date du jour", "es": "Fecha de hoy"},
}
MAX_SECTIONS = 60
MAX_BODY = 20_000

_MONTHS = {
    "en": (
        "January", "February", "March", "April", "May", "June", "July", "August", "September",
        "October", "November", "December",
    ),
    "fr": (
        "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre",
    ),
    "es": (
        "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
        "octubre", "noviembre", "diciembre",
    ),
}  # fmt: skip


def format_date(value: date, language: str) -> str:
    months = _MONTHS.get(language, _MONTHS["en"])
    month = months[value.month - 1]
    if language == "fr":
        return f"{value.day} {month} {value.year}"
    if language == "es":
        return f"{value.day} de {month} de {value.year}"
    return f"{month} {value.day}, {value.year}"


# --- validation ---------------------------------------------------------------------------------


def validate_sections(sections) -> None:
    if not isinstance(sections, list) or not sections:
        raise ValidationError({"sections": "Add at least one section."})
    if len(sections) > MAX_SECTIONS:
        raise ValidationError({"sections": f"At most {MAX_SECTIONS} sections."})
    seen = set()
    for index, section in enumerate(sections, start=1):
        if not isinstance(section, dict):
            raise ValidationError({"sections": f"Section {index} is not valid."})
        section_id = str(section.get("id", ""))
        if not section_id or section_id in seen:
            raise ValidationError({"sections": f"Section {index} needs a unique id."})
        seen.add(section_id)
        heading, body = section.get("heading", ""), section.get("body", "")
        if not isinstance(heading, str) or not isinstance(body, str):
            raise ValidationError({"sections": f"Section {index}: heading and body are text."})
        if len(heading) > 255 or len(body) > MAX_BODY:
            raise ValidationError({"sections": f"Section {index} is too long."})
        if not heading.strip() and not body.strip():
            raise ValidationError({"sections": f"Section {index} is empty."})


def validate_variables(variables) -> None:
    if not isinstance(variables, list):
        raise ValidationError({"variables": "Must be a list."})
    keys = set()
    for index, variable in enumerate(variables, start=1):
        if not isinstance(variable, dict):
            raise ValidationError({"variables": f"Field {index} is not valid."})
        key = str(variable.get("key", ""))
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,40}", key):
            raise ValidationError(
                {"variables": f"Field {index}: key must be lowercase letters, digits or _."}
            )
        if key in keys or key in BUILTIN_VARIABLES:
            raise ValidationError({"variables": f"Field key '{key}' is already used."})
        keys.add(key)
        if variable.get("type", "text") not in VARIABLE_TYPES:
            raise ValidationError({"variables": f"Field '{key}': unknown type."})
        if not str(variable.get("label", "")).strip():
            raise ValidationError({"variables": f"Field '{key}' needs a label."})


def clean_values(variables: list[dict], values) -> dict[str, str]:
    """Keeps only declared fields, as trimmed strings; dates must be YYYY-MM-DD."""
    if not isinstance(values, dict):
        raise ValidationError({"values": "Must be an object."})
    cleaned: dict[str, str] = {}
    for variable in variables:
        key = variable["key"]
        raw = values.get(key, "")
        value = "" if raw is None else str(raw).strip()[:5000]
        if value and variable.get("type") == "date":
            try:
                date.fromisoformat(value)
            except ValueError as error:
                raise ValidationError({"values": f"{variable['label']}: invalid date."}) from error
        cleaned[key] = value
    return cleaned


# --- rendering ----------------------------------------------------------------------------------


def builtin_values(contract) -> dict[str, str]:
    lawyer = contract.created_by
    return {
        "client_name": contract.client.display_name,
        "client_email": contract.client.primary_email,
        "firm_name": contract.organization.name,
        "lawyer_name": f"{lawyer.first_name} {lawyer.last_name}".strip() or lawyer.email,
        "matter_title": contract.matter.title if contract.matter_id else "",
        "today": format_date(timezone.localdate(), contract.language),
    }


def _display_value(variable: dict, value: str, language: str) -> str:
    if value and variable.get("type") == "date":
        return format_date(date.fromisoformat(value), language)
    return value


def render_contract(contract) -> dict:
    """{"title", "language", "sections": [{"id","heading","body"}], "missing": [labels]}.

    Missing values are shown as [Label] so the lawyer sees exactly what still needs filling;
    a contract can't be sent while anything is missing."""
    by_key = {variable["key"]: variable for variable in contract.variables}
    values = {**builtin_values(contract)}
    for key, variable in by_key.items():
        values[key] = _display_value(variable, contract.values.get(key, ""), contract.language)
    missing: list[str] = []

    def fill(text: str) -> str:
        def replace(match: re.Match) -> str:
            key = match.group(1)
            value = values.get(key, "")
            if value:
                return value
            label = (
                by_key[key]["label"]
                if key in by_key
                else BUILTIN_VARIABLES.get(key, {}).get(contract.language, key)
            )
            if label not in missing:
                missing.append(label)
            return f"[{label}]"

        return PLACEHOLDER.sub(replace, text)

    sections = [
        {
            "id": section["id"],
            "heading": fill(section.get("heading", "")).strip(),
            "body": fill(section.get("body", "")).strip(),
        }
        for section in contract.sections
    ]
    return {
        "title": fill(contract.title),
        "language": contract.language,
        "sections": sections,
        "missing": missing,
    }


def fingerprint(rendered: dict) -> str:
    """SHA-256 over the canonical signed text (title, language, sections)."""
    canonical = json.dumps(
        {key: rendered[key] for key in ("title", "language", "sections")},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
