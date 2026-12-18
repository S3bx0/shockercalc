from dataclasses import replace
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from tpof.core.models import FreezingInputs, FreezingResults, Product
from tpof.mobile.offline_job_comparison import build_cooling_comparison, format_cooling_value
from tpof.mobile.offline_job_report import build_cooling_job_pdf
from tpof.mobile.offline_jobs import CoolingJob, CoolingSnapshot

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "assets" / "fonts" / "DejaVuSans.ttf"
SAVED_AT = datetime(2026, 11, 26, 9, 30, tzinfo=timezone.utc)
UPDATED_AT = datetime(2026, 11, 26, 12, 12, tzinfo=timezone.utc)
EXPORTED_AT = datetime(2026, 11, 27, 15, 18, tzinfo=timezone.utc)


def _job(*, compare: bool) -> CoolingJob:
    results_a = FreezingResults(
        produkt=Product("Żółta gruszka", "Owoce", c1=73.93),
        inputs=FreezingInputs(masa_kg=1250, T_pocz_C=12, T_konc_C=-19, czas_h=5),
        T_zam_uzyte_C=-1.52,
        T_zam_szacunkowy=True,
        Q_schladzanie_kJ=360.012,
        Q_zamrozenie_kJ=1000.012,
        Q_domrozenie_kJ=45.0,
        P_schladzanie_kW=0.020001,
        P_zamrozenie_kW=0.055556,
        P_domrozenie_kW=0.0025,
    )
    variant_a = CoolingSnapshot(
        id="00000000-0000-0000-0000-000000000001",
        results=results_a,
        source="catalog",
        mass_unit="t",
        calculated_at=SAVED_AT,
        model_revision="test-model",
        app_version="1.5.17",
    )
    variant_b = replace(
        variant_a,
        id="00000000-0000-0000-0000-000000000002",
        calculated_at=UPDATED_AT,
        source="custom",
        results=replace(
            results_a,
            inputs=replace(results_a.inputs, czas_h=4),
            T_zam_szacunkowy=False,
            Q_schladzanie_kJ=0,
            Q_zamrozenie_kJ=1000.016,
            P_schladzanie_kW=0,
            P_zamrozenie_kW=0.1,
        ),
    )
    return CoolingJob(
        id="00000000-0000-0000-0000-000000000003",
        title="Mroźnia Łódź",
        created_at=SAVED_AT,
        updated_at=UPDATED_AT,
        variant_a=variant_a,
        variant_b=variant_b if compare else None,
    )


def test_deltas_are_computed_before_rounding_and_preserve_direction():
    job = _job(compare=True)
    comparison = build_cooling_comparison(job)
    rows = {row.key: row for row in comparison.rows}

    assert {row.unit for row in rows.values()} == {"h", "kJ", "kW"}
    assert len(rows) == 9
    assert comparison.different_process_times
    assert "różn" in (comparison.process_times_note or "").lower()
    assert rows["time"].delta == -1
    assert rows["time"].percent == -20
    assert rows["freezing_energy"].delta == pytest.approx(0.004)
    assert rows["freezing_energy"].percent == pytest.approx(0.004 / 1000.012 * 100)
    assert rows["cooling_energy"].b == 0
    assert rows["cooling_energy"].delta == -360.012


def test_zero_baseline_has_no_percent_and_absent_b_has_no_delta():
    job = _job(compare=True)
    zero_a = replace(
        job.variant_a,
        results=replace(job.variant_a.results, Q_zamrozenie_kJ=0),
    )
    zero_row = next(
        row
        for row in build_cooling_comparison(replace(job, variant_a=zero_a)).rows
        if row.key == "freezing_energy"
    )
    assert zero_row.delta == pytest.approx(1000.016)
    assert zero_row.percent is None

    single = build_cooling_comparison(_job(compare=False))
    assert single.process_times_note is None
    assert all(row.b is None and row.delta is None and row.percent is None for row in single.rows)


def test_values_and_differing_time_note_follow_application_language():
    comparison = build_cooling_comparison(_job(compare=True), language="en")

    assert comparison.rows[0].label == "Process time"
    assert "different process times" in (comparison.process_times_note or "")
    assert format_cooling_value(1.25, "h", signed=True) == "+1,25 h"
    assert format_cooling_value(-1.25, "h", language="en") == "-1.25 h"
    assert format_cooling_value(0.004, "kJ", signed=True) == "+0,004 kJ"
    assert format_cooling_value(0, "kW", signed=True) == "0,00 kW"
    assert format_cooling_value(None, "kW") == "—"


def _pdf_text(job: CoolingJob, *, language: str = "pl") -> str:
    data = build_cooling_job_pdf(job, font_path=FONT, exported_at=EXPORTED_AT, language=language)
    assert data.startswith(b"%PDF-")
    return "\n".join(page.extract_text() for page in PdfReader(BytesIO(data)).pages)


def test_single_variant_pdf_contains_input_dates_and_all_stages_without_raw_properties():
    text = _pdf_text(_job(compare=False))

    for expected in (
        "Mroźnia Łódź",
        "Żółta gruszka",
        "Wariant A",
        "1,250 t (1250,00 kg)",
        "12,00 °C",
        "-19,00 °C",
        "5,00 h",
        "-1,52 °C",
        "szacunkowa",
        "Schładzanie",
        "Zamrażanie",
        "Domrażanie",
        "Utworzono zlecenie: 2026-11-26 09:30 UTC",
        "Zaktualizowano zlecenie: 2026-11-26 12:12 UTC",
        "Wygenerowano raport: 2026-11-27 15:18 UTC",
        "test-model",
    ):
        assert expected in text
    assert "Wariant B" not in text
    assert "73,93" not in text


def test_comparison_pdf_contains_both_variants_and_explains_time_difference():
    text = " ".join(_pdf_text(_job(compare=True), language="en").split())

    for expected in (
        "Variant A",
        "Variant B",
        "Calculated: 2026-11-26 12:12 UTC",
        "B - A",
        "-1.00",
        "-20.00%",
        "different process times",
        "Cooling",
        "Freezing",
        "Deep-freezing",
        "Thermal energy",
    ):
        assert expected in text


@pytest.mark.parametrize("language, decimal", [("pl", ","), ("en", ".")])
def test_job_pdf_distinguishes_small_tonne_inputs_and_heat_assumptions(language, decimal):
    from tpof.core import calculate_freezing

    def variant(mass, end_temperature):
        product = Product("Truskawki", "Owoce", c1=3.8, c2=1.9, L1=280, wodaprocent=80)
        results = calculate_freezing(FreezingInputs(mass, 15, end_temperature, 2), product)
        return CoolingSnapshot.from_results(results, source="catalog", mass_unit="t")

    job = replace(_job(compare=True), variant_a=variant(6, 2), variant_b=variant(14, -18))
    text = " ".join(_pdf_text(job, language=language).split())
    assert f"0{decimal}006 t (6{decimal}00 kg)" in text
    assert f"0{decimal}014 t (14{decimal}00 kg)" in text
    assert text.count(f"-0{decimal}75 °C") == 2
    if language == "pl":
        assert "pomija ciepło utajone" in text
        assert "uwzględnia ciepło utajone" in text
    else:
        assert "excludes the latent heat" in text
        assert "includes the latent heat" in text
