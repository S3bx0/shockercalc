"""Build one offline PDF from the saved variants of a cooling job."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from tpof.core.formatters import includes_latent_heat
from tpof.mobile.android_bridge import _purge_host_arch_fonttools_so, _runtime_font_path
from tpof.mobile.i18n import translate
from tpof.mobile.offline_job_comparison import (
    CoolingComparisonRow,
    build_cooling_comparison,
    format_cooling_mass,
    format_cooling_value,
)

if TYPE_CHECKING:
    from fpdf import FPDF

    from tpof.mobile.offline_jobs import CoolingJob, CoolingSnapshot


_TEXT = {
    "title": ("Raport obliczeń chłodniczych", "Cooling calculation report"),
    "created": ("Utworzono zlecenie", "Job created"),
    "updated": ("Zaktualizowano zlecenie", "Job updated"),
    "exported": ("Wygenerowano raport", "Report generated"),
    "comparison": ("Porównanie wariantów", "Variant comparison"),
    "metric": ("Wielkość", "Metric"),
    "stage": ("Etap", "Stage"),
    "variant": ("Wariant", "Variant"),
    "calculated": ("Obliczono", "Calculated"),
    "app": ("Wersja aplikacji", "App version"),
    "model": ("Wersja modelu obliczeń", "Calculation model revision"),
    "product": ("Produkt", "Product"),
    "category": ("Kategoria", "Category"),
    "source": ("Źródło danych produktu", "Product data source"),
    "catalog": ("Katalog", "Catalog"),
    "custom": ("Produkt własny", "Custom product"),
    "mass": ("Masa", "Mass"),
    "initial_temperature": ("Temperatura początkowa", "Initial temperature"),
    "target_temperature": ("Temperatura końcowa", "Target temperature"),
    "freezing_temperature": (
        "Temperatura początkowego zamarzania", "Initial freezing point",
    ),
    "estimated": ("szacunkowa", "estimated"),
    "time": ("Czas procesu", "Process time"),
    "energy": ("Energia cieplna", "Thermal energy"),
    "power": ("Moc chłodnicza", "Cooling power"),
    "total": ("Razem", "Total"),
    "basis": (
        "Energia oznacza ciepło do odebrania. Moc jest średnią dla podanego czasu procesu.",
        "Energy means heat to be removed. Power is the average over the stated process time.",
    ),
}

_STAGES = ("cooling", "freezing", "deep_freezing", "total")


def _label(key: str, language: str) -> str:
    return _TEXT[key][1 if language == "en" else 0]


def _date(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _line(pdf: FPDF, text: str, *, size: int = 10, height: float = 5.2) -> None:
    pdf.set_font("DejaVu", size=size)
    pdf.multi_cell(0, height, text, new_x="LMARGIN", new_y="NEXT")


def _variant(
    pdf: FPDF,
    variant: CoolingSnapshot,
    letter: str,
    rows: tuple[CoolingComparisonRow, ...],
    language: str,
) -> None:
    from fpdf.fonts import FontFace

    _line(pdf, f"{_label('variant', language)} {letter}", size=14, height=9)
    _line(pdf, f"{_label('calculated', language)}: {_date(variant.calculated_at)}")
    _line(
        pdf,
        f"{_label('app', language)}: {variant.app_version} / "
        f"{_label('model', language)}: {variant.model_revision}",
    )

    result = variant.results
    product = variant.product
    inputs = variant.inputs
    freezing_temperature = format_cooling_value(result.T_zam_uzyte_C, "°C", language=language)
    if result.T_zam_szacunkowy:
        freezing_temperature += f" ({_label('estimated', language)})"
    for key, value in (
        ("product", product.nazwa),
        ("category", product.kategoria),
        ("source", _label(variant.source, language)),
        ("mass", format_cooling_mass(variant, language)),
        ("initial_temperature", format_cooling_value(inputs.T_pocz_C, "°C", language=language)),
        ("target_temperature", format_cooling_value(inputs.T_konc_C, "°C", language=language)),
        ("freezing_temperature", freezing_temperature),
        ("time", format_cooling_value(inputs.czas_h, "h", language=language)),
    ):
        _line(pdf, f"{_label(key, language)}: {value}")

    heat_key = "latent_heat_included" if includes_latent_heat(result) else "latent_heat_excluded"
    _line(pdf, translate(language, heat_key))
    pdf.ln(2)
    metrics = {row.key: row for row in rows}
    with pdf.table(
        borders_layout="HORIZONTAL_LINES",
        col_widths=(46, 27, 27),
        text_align=("LEFT", "RIGHT", "RIGHT"),
        headings_style=FontFace(fill_color=(230, 239, 246)),
        line_height=6,
    ) as table:
        table.row((
            _label("stage", language), f"{_label('energy', language)} (kJ)",
            f"{_label('power', language)} (kW)",
        ))
        for stage in _STAGES:
            energy = metrics[f"{stage}_energy"]
            power = metrics[f"{stage}_power"]
            table.row((
                _label("total", language) if stage == "total" else energy.label,
                format_cooling_value(energy.a if letter == "A" else energy.b, language=language),
                format_cooling_value(power.a if letter == "A" else power.b, language=language),
            ))


def _comparison(pdf: FPDF, rows: tuple[CoolingComparisonRow, ...], language: str) -> None:
    from fpdf.fonts import FontFace

    _line(pdf, _label("comparison", language), size=14, height=10)
    pdf.set_font("DejaVu", size=9)
    with pdf.table(
        borders_layout="HORIZONTAL_LINES",
        col_widths=(38, 16, 16, 16, 14),
        text_align=("LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT"),
        headings_style=FontFace(fill_color=(230, 239, 246)),
        line_height=6,
    ) as table:
        table.row((_label("metric", language), "A", "B", "B - A", "% A"))
        for row in rows:
            table.row((
                f"{row.label} ({row.unit})",
                format_cooling_value(row.a, row.unit, language=language, show_unit=False),
                format_cooling_value(row.b, row.unit, language=language, show_unit=False),
                format_cooling_value(row.delta, row.unit, signed=True, language=language, show_unit=False),
                format_cooling_value(row.percent, "%", signed=True, language=language),
            ))


def build_cooling_job_pdf(
    job: CoolingJob,
    *,
    font_path: Path | None = None,
    exported_at: datetime | None = None,
    language: str = "pl",
) -> bytes:
    """Render a job in A-only or A/B form, using its saved input and output values."""
    _purge_host_arch_fonttools_so()
    from fpdf import FPDF

    report_font = font_path if font_path is not None else _runtime_font_path()
    if report_font is None:
        raise FileNotFoundError("DejaVu Sans font is unavailable")

    pdf = FPDF(format="A4")
    pdf.set_margins(14, 15, 14)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_font("DejaVu", fname=str(report_font))
    pdf.set_title(f"{_label('title', language)} - {job.title}")
    pdf.add_page()

    pdf.set_text_color(30, 71, 103)
    _line(pdf, "Refrigeration Calc", size=11, height=7)
    _line(pdf, _label("title", language), size=18, height=11)
    pdf.set_text_color(15, 24, 33)
    _line(pdf, job.title, size=14, height=8)
    _line(pdf, f"{_label('created', language)}: {_date(job.created_at)}", size=9)
    _line(pdf, f"{_label('updated', language)}: {_date(job.updated_at)}", size=9)
    when = _date(exported_at if exported_at is not None else datetime.now(timezone.utc))
    _line(pdf, f"{_label('exported', language)}: {when}", size=9)
    pdf.ln(4)

    comparison = build_cooling_comparison(job, language=language)
    if job.variant_b is not None:
        _comparison(pdf, comparison.rows, language)
        pdf.ln(4)
    _line(pdf, _label("basis", language), size=9)
    if comparison.process_times_note is not None:
        _line(pdf, comparison.process_times_note, size=9)

    if job.variant_b is not None:
        pdf.add_page()
    else:
        pdf.ln(3)
    _variant(pdf, job.variant_a, "A", comparison.rows, language)
    if job.variant_b is not None:
        pdf.ln(5)
        _variant(pdf, job.variant_b, "B", comparison.rows, language)

    return bytes(pdf.output())
