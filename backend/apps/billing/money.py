"""Currency minor units and exact line arithmetic (integers only; never floats for money)."""

from decimal import ROUND_HALF_UP, Decimal

# ISO 4217 currencies with no minor unit. Everything else listed in the country catalog uses 2.
ZERO_DECIMAL_CURRENCIES = frozenset(
    {"XAF", "XOF", "JPY", "KRW", "VND", "CLP", "PYG", "UGX", "RWF", "GNF", "KMF", "DJF", "XPF"}
)
THREE_DECIMAL_CURRENCIES = frozenset({"BHD", "KWD", "OMR", "TND", "JOD", "IQD", "LYD"})


def minor_exponent(currency_code: str) -> int:
    code = (currency_code or "").upper()
    if code in ZERO_DECIMAL_CURRENCIES:
        return 0
    if code in THREE_DECIMAL_CURRENCIES:
        return 3
    return 2


def _round(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def line_amounts(*, quantity: Decimal, unit_price_minor: int, tax_rate_bps: int) -> tuple[int, int]:
    """(net amount, tax) in minor units for one line, each rounded half-up once."""
    net = _round(Decimal(quantity) * Decimal(unit_price_minor))
    tax = _round(Decimal(net) * Decimal(tax_rate_bps) / Decimal(10_000))
    return net, tax
