"""Present saved cooling calculations without recalculating their results."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tpof.core.models import FreezingResults
    from tpof.mobile.offline_jobs import CoolingJob


DIFFERENT_PROCESS_TIMES_NOTE = (
    "Warianty mają różne czasy procesu. Porównuj energię i moc wraz z czasem każdego wariantu."
)

_METRICS: tuple[tuple[str, str, str, str, Callable[[FreezingResults], float]], ...] = (
    ("time", "Czas procesu", "Process time", "h", lambda results: results.inputs.czas_h),
    ("total_energy", "Energia cieplna razem", "Total thermal energy", "kJ", lambda r: r.Q_total_kJ),
    ("total_power", "Moc chłodnicza razem", "Total cooling power", "kW", lambda r: r.P_total_kW),
    ("cooling_energy", "Schładzanie", "Cooling", "kJ", lambda r: r.Q_schladzanie_kJ),
    ("cooling_power", "Schładzanie", "Cooling", "kW", lambda r: r.P_schladzanie_kW),
    ("freezing_energy", "Zamrażanie", "Freezing", "kJ", lambda r: r.Q_zamrozenie_kJ),
    ("freezing_power", "Zamrażanie", "Freezing", "kW", lambda r: r.P_zamrozenie_kW),
    ("deep_freezing_energy", "Domrażanie", "Deep-freezing", "kJ", lambda r: r.Q_domrozenie_kJ),
    ("deep_freezing_power", "Domrażanie", "Deep-freezing", "kW", lambda r: r.P_domrozenie_kW),
)


@dataclass(frozen=True)
class CoolingComparisonRow:
    key: str
    label: str
    unit: str
    a: float
    b: float | None
    delta: float | None
    percent: float | None


@dataclass(frozen=True)
class CoolingComparison:
    rows: tuple[CoolingComparisonRow, ...]
    process_times_note: str | None

    @property
    def different_process_times(self) -> bool:
        return self.process_times_note is not None


def build_cooling_comparison(job: CoolingJob, *, language: str = "pl") -> CoolingComparison:
    """Use the figures stored by each variant. Differences always mean B minus A."""
    a = job.variant_a.results
    b = job.variant_b.results if job.variant_b is not None else None
    rows = []
    for key, label_pl, label_en, unit, value in _METRICS:
        value_a = value(a)
        value_b = value(b) if b is not None else None
        delta = value_b - value_a if value_b is not None else None
        percent = delta / value_a * 100 if delta is not None and value_a != 0 else None
        if percent is not None and not isfinite(percent):
            percent = None
        rows.append(CoolingComparisonRow(
            key, label_en if language == "en" else label_pl, unit,
            value_a, value_b, delta, percent,
        ))

    note = None
    if b is not None and b.inputs.czas_h != a.inputs.czas_h:
        note = (
            "The variants have different process times. "
            "Compare energy and power alongside the process time of each variant."
            if language == "en"
            else DIFFERENT_PROCESS_TIMES_NOTE
        )
    return CoolingComparison(tuple(rows), note)


def format_cooling_value(
    value: float | None, unit: str = "", *, signed: bool = False, language: str = "pl",
) -> str:
    """Format only at the rendering boundary. Use a dash for missing data."""
    if value is None:
        return "—"
    sign = "+" if signed and value != 0 else ""
    magnitude = abs(value)
    precision = ".3g" if 0 < magnitude < 0.005 or magnitude >= 1e9 else ".2f"
    text = f"{value or 0:{sign}{precision}}"
    if language != "en":
        text = text.replace(".", ",")
    return f"{text} {unit}" if unit and unit != "%" else text + unit
