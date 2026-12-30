from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from tpof.core.models import FreezingInputs, FreezingResults, Product
from tpof.mobile.offline_jobs import CoolingJob, CoolingSnapshot
from tpof.mobile.offline_jobs_view import OfflineJobsView, _input_rows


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

    assert (rows["mass"].a, rows["mass"].b) == ("1,250 t (1250,00 kg)", "1250,00 kg")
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


@pytest.mark.parametrize("language, decimal", [("pl", ","), ("en", ".")])
def test_distinct_tonne_inputs_keep_their_kg_equivalents(language, decimal):
    result = _result()

    def variant(mass, time):
        return CoolingSnapshot.from_results(
            replace(result, inputs=replace(result.inputs, masa_kg=mass, czas_h=time)),
            source="catalog",
            mass_unit="t",
        )

    rows = {row.key: row for row in _input_rows(variant(6, 1.001), variant(14, 1.004), language)}
    assert rows["mass"].changed
    assert rows["mass"].a == f"0{decimal}006 t (6{decimal}00 kg)"
    assert rows["mass"].b == f"0{decimal}014 t (14{decimal}00 kg)"
    assert rows["time"].a == f"1{decimal}001 h"
    assert rows["time"].b == f"1{decimal}004 h"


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


@dataclass
class _Action:
    title: str
    press: Callable[[], object]
    variant: str = "primary"


@pytest.mark.parametrize("language, decimal", [("pl", ","), ("en", ".")])
def test_same_title_jobs_show_local_time_and_saved_variants_and_open_the_right_job(
    monkeypatch,
    language,
    decimal,
):
    a = CoolingSnapshot.from_results(_result(), source="catalog")
    b = CoolingSnapshot.from_results(
        replace(
            a.results,
            produkt=replace(a.product, nazwa="Gruszki"),
            inputs=replace(a.inputs, masa_kg=14),
        ),
        source="custom",
        mass_unit="t",
    )
    morning = datetime(2026, 11, 27, 8, 24).astimezone()
    afternoon = datetime(2026, 11, 27, 15, 42).astimezone()
    first = CoolingJob("00000000-0000-0000-0000-000000000001", "Test", morning, morning, a)
    second = replace(
        first,
        id="00000000-0000-0000-0000-000000000002",
        updated_at=afternoon,
        variant_b=b,
    )
    view = OfflineJobsView(get_language=lambda: language)
    opened: list[CoolingJob] = []
    rows: list[SimpleNamespace] = []

    def column(**_):
        children: list[object] = []
        return SimpleNamespace(add_widget=children.append, children=children)

    monkeypatch.setattr(view, "_column", column)
    monkeypatch.setattr(view, "_button", _Action)
    monkeypatch.setattr(view, "_label", lambda text, **_: text)
    monkeypatch.setattr(view, "_open", lambda _, content, *_args: rows.extend(content.children))
    view.open_list([second, first], on_open=opened.append)
    latest, earlier = [
        "\n".join(widget for widget in row.children if isinstance(widget, str)) for row in rows
    ]
    assert "15:42" in latest and "08:24" in earlier
    assert f"A · Jabłka · 1250{decimal}00 kg" in earlier
    assert f"A · Jabłka · 1250{decimal}00 kg" in latest
    assert f"B · Gruszki · 0{decimal}014 t (14{decimal}00 kg)" in latest
    assert "Gruszki" not in earlier
    for row in rows:
        next(widget for widget in row.children if isinstance(widget, _Action)).press()
    assert opened == [second, first]


@pytest.mark.parametrize(
    ("language", "has_b", "expected_actions", "expected_events"),
    [
        (
            "pl",
            False,
            [("Utwórz B z A", "primary"), ("PDF wariantu A", "muted")],
            ["close", "clone", "export"],
        ),
        (
            "en",
            False,
            [("Create B from A", "primary"), ("Variant A PDF", "muted")],
            ["close", "clone", "export"],
        ),
        (
            "pl",
            True,
            [
                ("Edytuj zapisany B", "primary"),
                ("Przelicz B z A", "muted"),
                ("Wspólny PDF A i B", "muted"),
            ],
            ["close", "edit", "close", "clone", "export"],
        ),
        (
            "en",
            True,
            [
                ("Edit saved B", "primary"),
                ("Recalculate B from A", "muted"),
                ("Combined PDF for A and B", "muted"),
            ],
            ["close", "edit", "close", "clone", "export"],
        ),
    ],
)
def test_detail_opens_the_selected_variant_action(
    monkeypatch,
    language,
    has_b,
    expected_actions,
    expected_events,
):
    a = CoolingSnapshot.from_results(_result(), source="catalog")
    b = None
    if has_b:
        result_b = replace(a.results, inputs=replace(a.inputs, masa_kg=2000))
        b = CoolingSnapshot.from_results(result_b, source="catalog")
    timestamp = datetime(2026, 11, 27, tzinfo=timezone.utc)
    job = CoolingJob("00000000-0000-0000-0000-000000000001", "Zlecenie", timestamp, timestamp, a, b)
    view = OfflineJobsView(get_language=lambda: language)
    widgets: list[object] = []
    events: list[str] = []

    monkeypatch.setattr(view, "_column", lambda **_: SimpleNamespace(add_widget=widgets.append))
    monkeypatch.setattr(view, "_button", _Action)
    monkeypatch.setattr(view, "_label", lambda text, **_: text)
    for method in ("_result_row", "_paired_row", "_open"):
        monkeypatch.setattr(view, method, lambda *_, **__: None)
    monkeypatch.setattr(view, "close", lambda: events.append("close"))

    def record(event: str, selected: CoolingJob) -> None:
        assert selected is job
        events.append(event)

    view.open_detail(
        job,
        on_back=lambda: None,
        on_clone=lambda selected: record("clone", selected),
        on_edit_b=lambda selected: record("edit", selected),
        on_export=lambda selected: record("export", selected),
    )

    actions = [widget for widget in widgets if isinstance(widget, _Action)]
    assert [(action.title, action.variant) for action in actions] == expected_actions
    warning = (
        "Zapis zastąpi dotychczasowy wariant B. Wariant A pozostanie bez zmian."
        if language == "pl"
        else "Saving will replace variant B. Variant A will stay unchanged."
    )
    assert (warning in widgets) == has_b
    for action in actions:
        action.press()
    assert events == expected_events
