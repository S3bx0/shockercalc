from dataclasses import replace

from tpof.core.models import FreezingInputs, FreezingResults, Product
from tpof.mobile.offline_jobs import CoolingSnapshot
from tpof.mobile.offline_jobs_view import _input_rows


def _result() -> FreezingResults:
    return FreezingResults(
        produkt=Product("Jabłka", "Owoce", c1=3.78, c2=1.96, T_zam=-1.5, L1=281.25),
        inputs=FreezingInputs(masa_kg=1250, T_pocz_C=4, T_konc_C=-18, czas_h=6),
        T_zam_uzyte_C=-1.5,
    )


def test_input_comparison_preserves_units_and_marks_physical_differences():
    result = _result()
    a = CoolingSnapshot.from_results(result, source="catalog", mass_unit="t")
    b = CoolingSnapshot.from_results(
        replace(
            result,
            inputs=replace(result.inputs, T_konc_C=-22, czas_h=8),
            T_zam_szacunkowy=True,
        ),
        source="catalog",
    )

    rows = {row.key: row for row in _input_rows(a, b, "pl")}

    assert (rows["mass"].a, rows["mass"].b) == ("1,25 t", "1250,00 kg")
    assert {row.key for row in rows.values() if row.changed} == {
        "end_temperature",
        "time",
        "freezing_point",
    }
    assert (rows["end_temperature"].a, rows["end_temperature"].b) == ("-18,00 °C", "-22,00 °C")
    assert (rows["freezing_point"].a, rows["freezing_point"].b) == (
        "-1,50 °C",
        "-1,50 °C (szacunkowo)",
    )


def test_input_comparison_reports_product_change_without_exposing_thermal_data():
    result = _result()
    a = CoolingSnapshot.from_results(result, source="catalog")
    b = CoolingSnapshot.from_results(
        replace(result, produkt=replace(result.produkt, c1=3.89)), source="catalog"
    )

    rows = _input_rows(a, b, "pl")

    assert [row.key for row in rows] == [
        "product",
        "source",
        "mass",
        "start_temperature",
        "end_temperature",
        "time",
        "freezing_point",
    ]
    assert (rows[0].a, rows[0].b, rows[0].changed) == ("Jabłka", "Jabłka", True)
    assert all(row.b is None and not row.changed for row in _input_rows(a, None, "en"))
