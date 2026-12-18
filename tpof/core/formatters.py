"""Formatowanie wyników do tekstu — używane przez UI i generator PDF."""

from __future__ import annotations

from .models import FreezingResults


def format_input_number(value: float, *, min_decimals: int = 2, language: str = "en") -> str:
    """Keep input precision after unit conversions without exposing float noise."""
    text = format(value or 0, ".12g")
    if "e" not in text:
        whole, _, fraction = text.partition(".")
        text = f"{whole}.{fraction.ljust(min_decimals, '0')}"
    return text.replace(".", ",") if language == "pl" else text


def includes_latent_heat(results: FreezingResults) -> bool:
    """Read the recorded balance, including for previously saved calculations."""
    return results.Q_zamrozenie_kJ > 0


def _fmt(value, suffix: str = "", precision: int = 2) -> str:
    if value is None:
        return "brak danych"
    return f"{float(value):.{precision}f}{suffix}"


def format_results_text(
    results: FreezingResults, *, include_product_properties: bool = True
) -> str:
    """Zwraca wieloliniowy raport tekstowy gotowy do pokazania w UI."""
    p = results.produkt
    i = results.inputs

    T_zam_warning = (
        " (szacunkowo — brak danych katalogowych)"
        if results.T_zam_szacunkowy
        else ""
    )

    lines = [
        "--- Wyniki obliczeń ---",
        f"Nazwa produktu: {p.nazwa}",
        f"Masa [kg]: {format_input_number(i.masa_kg)}",
    ]
    if include_product_properties:
        lines.extend(
            [
                f"Ciepło właściwe powyżej zamrażania [kJ/kg·K]: {_fmt(p.c1)}",
                f"Ciepło właściwe poniżej zamrażania [kJ/kg·K]: {_fmt(p.c2)}",
                f"Zawartość wody [%]: {_fmt(p.wodaprocent)}",
                f"Ciepło topnienia [kJ/kg]: {_fmt(p.L1)}",
            ]
        )
    lines.extend(
        [
            f"Temperatura początkowa [°C]: {format_input_number(i.T_pocz_C)}",
            f"Temperatura końcowa [°C]: {format_input_number(i.T_konc_C)}",
        ]
    )
    if include_product_properties:
        lines.append(
            "Temperatura początkowego zamarzania [°C]: "
            f"{format_input_number(results.T_zam_uzyte_C)}{T_zam_warning}"
        )
    else:
        if results.T_zam_szacunkowy:
            point = format_input_number(results.T_zam_uzyte_C, language="pl")
            lines.append(f"Szacowany punkt zamarzania wynosi {point} °C.")
        action = "uwzględnia" if includes_latent_heat(results) else "pomija"
        lines.append(f"Bilans {action} ciepło utajone zamrażania.")
    lines.extend(
        [
            f"Czas pracy [h]: {format_input_number(i.czas_h)}",
            f"Moc potrzebna do schłodzenia [kW]: {results.P_schladzanie_kW:.2f}",
            f"Moc potrzebna do zamrożenia [kW]: {results.P_zamrozenie_kW:.2f}",
            f"Moc potrzebna do domrożenia [kW]: {results.P_domrozenie_kW:.2f}",
            f"Suma mocy potrzebnej [kW]: {results.P_total_kW:.2f}",
        ]
    )
    return "\n".join(lines) + "\n"
