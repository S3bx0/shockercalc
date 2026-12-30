"""Mobile input parsing and validation helpers."""

from decimal import Decimal, InvalidOperation, localcontext
from math import inf


def _scaled_mass(raw: str, exponent: int) -> Decimal:
    """Scale before converting to float so 1.001 t and 1001 kg compare equally."""
    try:
        value = Decimal(raw.strip().replace(",", "."))
        if not value.is_finite() or not 0 < float(value) < inf:
            raise ValueError("Invalid mass")
        with localcontext() as context:
            context.prec = max(context.prec, len(raw))
            converted = value.scaleb(exponent)
    except InvalidOperation as exc:
        raise ValueError("Invalid mass") from exc
    if not 0 < float(converted) < inf:
        raise ValueError("Mass outside calculator range")
    return converted


def parse_mass_kg(raw: str, *, tonnes: bool) -> float:
    return float(_scaled_mass(raw, 3 if tonnes else 0))


def convert_mass_text(raw: str, *, to_tonnes: bool) -> str:
    """Shift the decimal point without rounding a displayed batch mass."""
    converted = _scaled_mass(raw, -3 if to_tonnes else 3)
    text = format(converted, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",") if "," in raw else text


def _numeric_input_filter(value: str, _from_undo: bool = False) -> str:
    """Pozwala wpisywac liczby z polskim przecinkiem i znakiem minus."""
    return "".join(char for char in str(value) if char in "0123456789-.,")
