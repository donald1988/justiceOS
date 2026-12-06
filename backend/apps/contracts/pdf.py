"""PDF of a contract: firm letterhead (logo, colour), the sections, a signature page and, once
signed, an electronic-signature certificate listing every event with time, IP and fingerprint.

Uses fpdf2's built-in fonts, which cover Latin-1 (English, French, Spanish); typographic
characters outside it are replaced with their plain equivalents.
"""

import base64
import io
from datetime import datetime

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from apps.documents.storage import get_storage_provider

from .models import Contract, ContractSigner, FirmBranding

_REPLACEMENTS = {
    "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
    "…": "...", "•": "-", " ": " ", " ": " ", "€": "EUR",
}  # fmt: skip

LABELS = {
    "en": {
        "signatures": "Signatures",
        "client": "Client",
        "firm": "For the firm",
        "signed": "Signed electronically on",
        "pending": "Not signed yet",
        "certificate": "Electronic signature certificate",
        "contract_id": "Contract ID",
        "fingerprint": "Document fingerprint (SHA-256)",
        "events": "Audit trail (times in UTC)",
        "draft": "DRAFT - not sent for signature",
        "page": "Page",
        "consent": "Each signer agreed to sign electronically and that this signature is "
        "legally binding as a handwritten one.",
    },
    "fr": {
        "signatures": "Signatures",
        "client": "Client",
        "firm": "Pour le cabinet",
        "signed": "Signé électroniquement le",
        "pending": "Pas encore signé",
        "certificate": "Certificat de signature électronique",
        "contract_id": "Identifiant du contrat",
        "fingerprint": "Empreinte du document (SHA-256)",
        "events": "Journal d'audit (heures UTC)",
        "draft": "BROUILLON - non envoyé pour signature",
        "page": "Page",
        "consent": "Chaque signataire a accepté de signer électroniquement et que cette "
        "signature l'engage comme une signature manuscrite.",
    },
    "es": {
        "signatures": "Firmas",
        "client": "Cliente",
        "firm": "Por el despacho",
        "signed": "Firmado electrónicamente el",
        "pending": "Aún sin firmar",
        "certificate": "Certificado de firma electrónica",
        "contract_id": "ID del contrato",
        "fingerprint": "Huella del documento (SHA-256)",
        "events": "Registro de auditoría (horas UTC)",
        "draft": "BORRADOR - no enviado para firma",
        "page": "Página",
        "consent": "Cada firmante aceptó firmar electrónicamente y que esta firma le obliga "
        "igual que una firma manuscrita.",
    },
}


def _latin1(text: str) -> str:
    for source, target in _REPLACEMENTS.items():
        text = text.replace(source, target)
    return text.encode("latin-1", "replace").decode("latin-1")


def _multi(pdf: FPDF, width: float, height: float, text: str, **kwargs) -> None:
    """A paragraph that always returns to the left margin (fpdf2 otherwise stays at the right)."""
    pdf.multi_cell(width, height, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT, **kwargs)


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    try:
        return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)
    except (ValueError, IndexError):
        return 31, 58, 95


def _utc(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S UTC")


class _ContractPDF(FPDF):
    def __init__(self, *, footer_text: str, page_label: str) -> None:
        super().__init__(format="A4")
        self.footer_text = footer_text
        self.page_label = page_label
        self.set_auto_page_break(auto=True, margin=20)
        self.set_margins(20, 18, 20)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Helvetica", size=8)
        self.set_text_color(120, 120, 120)
        text = f"{self.footer_text}    " if self.footer_text else ""
        self.cell(0, 6, _latin1(f"{text}{self.page_label} {self.page_no()}/{{nb}}"), align="C")


def _logo_bytes(branding: FirmBranding | None) -> bytes | None:
    if not branding or not branding.logo_key:
        return None
    try:
        with get_storage_provider().open(key=branding.logo_key) as handle:
            return handle.read()
    except OSError:
        return None


def build_pdf(contract: Contract, rendered: dict) -> bytes:
    labels = LABELS.get(contract.language, LABELS["en"])
    branding = FirmBranding.objects.filter(organization_id=contract.organization_id).first()
    accent = _hex_to_rgb(branding.accent_color if branding else "#1F3A5F")
    pdf = _ContractPDF(footer_text=branding.footer if branding else "", page_label=labels["page"])
    pdf.alias_nb_pages()
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    # Letterhead: logo left, firm name and details right.
    top = pdf.get_y()
    logo = _logo_bytes(branding)
    if logo:
        try:
            pdf.image(io.BytesIO(logo), x=pdf.l_margin, y=top, h=18)
        except Exception:  # noqa: BLE001 - a broken logo must never block a contract
            logo = None
    pdf.set_xy(pdf.l_margin + (60 if logo else 0), top)
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(*accent)
    _multi(pdf, width - (60 if logo else 0), 6, _latin1(contract.organization.name), align="R")
    if branding and branding.letterhead:
        pdf.set_x(pdf.l_margin + (60 if logo else 0))
        pdf.set_font("Helvetica", size=8)
        pdf.set_text_color(90, 90, 90)
        _multi(pdf, width - (60 if logo else 0), 4, _latin1(branding.letterhead), align="R")
    pdf.set_y(max(pdf.get_y(), top + 20) + 2)
    pdf.set_draw_color(*accent)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(6)

    if contract.status == Contract.Status.DRAFT:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(180, 40, 40)
        pdf.cell(0, 5, _latin1(labels["draft"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(2)

    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(20, 20, 20)
    _multi(pdf, 0, 8, _latin1(rendered["title"]))
    pdf.ln(3)

    for index, section in enumerate(rendered["sections"], start=1):
        if section["heading"]:
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(*accent)
            _multi(pdf, 0, 6, _latin1(f"{index}. {section['heading']}"))
            pdf.ln(1)
        if section["body"]:
            pdf.set_font("Helvetica", size=10)
            pdf.set_text_color(30, 30, 30)
            _multi(pdf, 0, 5, _latin1(section["body"]))
        pdf.ln(4)

    _signature_page(pdf, contract, labels, accent)
    if contract.status in (Contract.Status.COMPLETED, Contract.Status.DECLINED):
        _certificate_page(pdf, contract, labels, accent)
    return bytes(pdf.output())


def _signature_page(pdf: FPDF, contract: Contract, labels: dict, accent) -> None:
    if pdf.get_y() > pdf.h - 90:
        pdf.add_page()
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*accent)
    pdf.cell(0, 7, _latin1(labels["signatures"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    signers = list(contract.signers.all()) or []
    for signer in signers:
        if pdf.get_y() > pdf.h - 55:
            pdf.add_page()
        pdf.ln(3)
        role = labels["client"] if signer.role == ContractSigner.Role.CLIENT else labels["firm"]
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(30, 30, 30)
        pdf.cell(0, 5, _latin1(f"{role}: {signer.name}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        if signer.status == ContractSigner.Status.SIGNED and signer.signed_at:
            image = _signature_png(signer.signature_image)
            if image:
                try:
                    pdf.image(io.BytesIO(image), x=pdf.l_margin, h=18)
                except Exception:  # noqa: BLE001 - fall back to the typed name
                    image = None
            pdf.set_font("Times", "I", 14)
            pdf.cell(0, 7, _latin1(signer.typed_name), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_font("Helvetica", size=8)
            pdf.set_text_color(90, 90, 90)
            pdf.cell(
                0,
                4,
                _latin1(f"{labels['signed']} {_utc(signer.signed_at)} - {signer.email}"),
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
        else:
            pdf.set_font("Helvetica", "I", 9)
            pdf.set_text_color(140, 140, 140)
            pdf.cell(0, 12, _latin1(labels["pending"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_draw_color(200, 200, 200)
        pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.l_margin + 80, pdf.get_y() + 1)


def _certificate_page(pdf: FPDF, contract: Contract, labels: dict, accent) -> None:
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(*accent)
    pdf.cell(0, 8, _latin1(labels["certificate"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)
    pdf.set_font("Helvetica", size=9)
    pdf.set_text_color(30, 30, 30)
    for label, value in (
        (labels["contract_id"], str(contract.id)),
        (labels["fingerprint"], contract.content_hash),
    ):
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 5, _latin1(label), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Courier", size=8)
        _multi(pdf, 0, 4, value)
        pdf.ln(1)
    pdf.set_font("Helvetica", "I", 8)
    _multi(pdf, 0, 4, _latin1(labels["consent"]))
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, _latin1(labels["events"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", size=8)
    for event in contract.events.all():
        line = f"{_utc(event.created_at)}  {event.get_kind_display()}"
        if event.actor_name:
            line += f"  -  {event.actor_name}"
        if event.ip_address:
            line += f"  -  IP {event.ip_address}"
        _multi(pdf, 0, 4, _latin1(line))
    pdf.ln(1)


def _signature_png(data_url: str) -> bytes | None:
    prefix = "data:image/png;base64,"
    if not data_url.startswith(prefix):
        return None
    try:
        return base64.b64decode(data_url[len(prefix) :], validate=True)
    except ValueError:
        return None
