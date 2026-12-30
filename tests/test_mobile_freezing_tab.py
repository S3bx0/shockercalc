import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType

import pytest

from tpof.core import Product
from tpof.mobile.layout import compute_metrics
from tpof.mobile.tabs.freezing import (
    FreezingStageView,
    FreezingTabController,
    FreezingTabView,
)

ROOT = Path(__file__).parents[1]


def test_freezing_view_has_a_separate_composition_boundary():
    controller_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing.py"
    ).read_text(encoding="utf-8")
    view_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing_view.py"
    ).read_text(encoding="utf-8")

    assert "class FreezingTabViewCompositionMixin" in view_source
    assert "class FreezingTabView" in view_source
    assert "class FreezingStageView" in view_source
    assert "def build(self: Any) -> FreezingTabView:" in view_source
    assert "FreezingTabViewCompositionMixin," in controller_source
    assert "def build(self) -> FreezingTabView:" not in controller_source
    assert "from kivy.uix.image import AsyncImage" not in controller_source
    assert "from kivymd.uix.card import MDCard" not in controller_source
    assert "class FreezingTabView:" not in controller_source
    assert "class FreezingStageView:" not in controller_source
    assert "from tpof.mobile.tabs.freezing import" not in view_source
    assert len(controller_source.splitlines()) <= 820


def test_freezing_product_selection_has_a_separate_module_boundary():
    controller_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing.py"
    ).read_text(encoding="utf-8")
    products_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing_products.py"
    ).read_text(encoding="utf-8")

    assert "class FreezingProductSelectionMixin" in products_source
    assert (
        "FreezingProductSelectionMixin," in controller_source
        and "FreezingTabViewCompositionMixin," in controller_source
    )
    assert "def open_category_menu(" not in controller_source
    assert "def open_product_menu(" not in controller_source
    assert "def refresh_product_search_results(" not in controller_source
    assert "def select_product(" not in controller_source
    assert "_search_product_names" not in controller_source
    assert "def calculate(" not in products_source
    assert "from tpof.mobile.tabs.freezing import" not in products_source
    assert len(controller_source.splitlines()) <= 590


def test_freezing_calculation_workflow_has_a_separate_module_boundary():
    controller_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing.py"
    ).read_text(encoding="utf-8")
    workflow_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing_workflow.py"
    ).read_text(encoding="utf-8")

    assert "class FreezingCalculationWorkflowMixin" in workflow_source
    assert "FreezingCalculationWorkflowMixin," in controller_source
    assert "def clear_validation(" not in controller_source
    assert "def _parse_required_field(" not in controller_source
    assert "def temperature_warning(" not in controller_source
    assert "def validate_temperature(" not in controller_source
    assert "def calculate(" not in controller_source
    assert "FreezingInputs" not in controller_source
    assert "calculate_freezing" not in controller_source
    assert "find_product" not in controller_source
    assert "class _FreezingResultsPresenter(Protocol)" in workflow_source
    assert "STAGE_COLORS" not in workflow_source
    assert "stage.bar.value" not in workflow_source
    assert "from tpof.mobile.tabs.freezing import" not in workflow_source
    assert len(controller_source.splitlines()) <= 390


def test_freezing_results_have_a_separate_presentation_boundary():
    controller_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing.py"
    ).read_text(encoding="utf-8")
    results_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing_results.py"
    ).read_text(encoding="utf-8")

    assert "class FreezingResultsPresentationMixin" in results_source
    assert "FreezingResultsPresentationMixin," in controller_source
    assert "def total_text(" not in controller_source
    assert "def render_results(" not in controller_source
    assert "def reset_inputs(" not in controller_source
    assert "def total_text(" in results_source
    assert "def render_results(" in results_source
    assert "def reset_inputs(" in results_source
    assert "def calculate(" not in results_source
    assert "FreezingInputs" not in results_source
    assert "from tpof.mobile.tabs.freezing import" not in results_source
    assert len(controller_source.splitlines()) <= 300


def test_freezing_theme_and_layout_have_a_separate_presentation_boundary():
    controller_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing.py"
    ).read_text(encoding="utf-8")
    presentation_source = (
        ROOT / "tpof" / "mobile" / "tabs" / "freezing_presentation.py"
    ).read_text(encoding="utf-8")

    assert "class FreezingTabPresentationMixin" in presentation_source
    assert "FreezingTabPresentationMixin," in controller_source
    assert "def apply_theme(" not in controller_source
    assert "def apply_layout(" not in controller_source
    assert "def apply_theme(" in presentation_source
    assert "def apply_layout(" in presentation_source
    assert "def refresh_texts(" not in presentation_source
    assert "from tpof.mobile.tabs.freezing import" not in presentation_source
    assert len(controller_source.splitlines()) <= 180


class _Widget:
    def __init__(self, text=""):
        self.text = text
        self.texture_size = (0, 0)
        self.hint_text = ""
        self.helper_text = ""
        self.helper_text_mode = ""
        self.height = 0
        self.width = 0
        self.opacity = 0
        self.disabled = False
        self.error = False
        self.value = 0
        self.source = ""
        self.children = []
        self.scroll_y = 0

    def add_widget(self, widget, index=0):
        self.children.insert(index, widget)

    def remove_widget(self, widget):
        self.children.remove(widget)

    def clear_widgets(self):
        self.children.clear()


class _Scroll(_Widget):
    def __init__(self):
        super().__init__()
        self.calls = []

    def scroll_to(self, widget, **kwargs):
        self.calls.append((widget, kwargs))


class _Window:
    def __init__(self, softinput_mode="below_target"):
        self.softinput_mode = softinput_mode


class _Dialog:
    def __init__(self):
        self.dismissed = False

    def dismiss(self):
        self.dismissed = True


def _stage() -> FreezingStageView:
    return FreezingStageView(
        row=_Widget(),
        head=_Widget(),
        icon_chip=_Widget(),
        icon=_Widget(),
        name_label=_Widget(),
        value_label=_Widget("—"),
        bar=_Widget(),
    )


def _view() -> FreezingTabView:
    return FreezingTabView(
        scroll=_Scroll(),
        content=_Widget(),
        product_card=_Widget(),
        product_title_row=_Widget(),
        product_title_label=_Widget(),
        add_product_button=_Widget(),
        product_hint_label=_Widget(),
        product_body=_Widget(),
        product_controls=_Widget(),
        category_button=_Widget(),
        category_field_box=_Widget(),
        category_error_line=_Widget(),
        product_button=_Widget(),
        product_field_box=_Widget(),
        product_error_line=_Widget(),
        image_box=_Widget(),
        image_placeholder=_Widget(),
        image_placeholder_label=_Widget(),
        product_image=_Widget(),
        params_card=_Widget(),
        params_title_label=_Widget(),
        mass_row=_Widget(),
        mass_input=_Widget("100"),
        unit_button=_Widget("kg"),
        temp_start_input=_Widget("5"),
        temp_end_input=_Widget("-18"),
        time_input=_Widget("24"),
        results_card=_Widget(),
        results_title_row=_Widget(),
        results_title_label=_Widget(),
        action_row=_Widget(),
        calculate_button=_Widget(),
        pdf_button=_Widget(),
        clear_button=_Widget(),
        total_area=_Widget(),
        example_caption=_Widget(),
        total_label=_Widget(),
        calculation_note=_Widget(),
        job_open_button=_Widget(),
        job_actions=_Widget(),
        example_button=_Widget(),
        form_notice=_Widget(),
        job_save_button=_Widget(),
        job_draft_label=_Widget(),
        stages={
            "schladzanie": _stage(),
            "zamrozenie": _stage(),
            "domrozenie": _stage(),
        },
    )


def _controller(*, access=True, display_product=lambda name: name):
    product = Product(
        nazwa="Szynka",
        kategoria="Mieso",
        c1=3.2,
        c2=1.7,
        T_zam=-2.0,
        L1=240.0,
    )
    state = {
        "messages": [],
        "events": [],
        "marked": [],
        "cleared": [],
        "styled": [],
        "exceptions": [],
        "recent": [],
    }

    def translate(key, **kwargs):
        values = ",".join(
            f"{name}={value}" for name, value in sorted(kwargs.items())
        )
        return f"{key}({values})" if values else key

    def ensure_product_access(_category, _name, publish_result):
        if access:
            publish_result()
        return access

    controller = FreezingTabController(
        catalog={"Mieso": [product]},
        categories=["Mieso"],
        translate=translate,
        display_category=lambda category: f"display:{category}",
        display_product=display_product,
        card_bg=lambda: (0, 0, 0, 1),
        total_color=(0, 1, 0, 1),
        numeric_input_filter=lambda *_args: True,
        register_themed_card=lambda _card: None,
        bind_keyboard_scroll=lambda _fields, _scroll: None,
        style_button=lambda button, variant: state["styled"].append(
            (button, variant)
        ),
        clear_field_error=lambda field: state["cleared"].append(field),
        mark_field_error=lambda field, message=None: state["marked"].append(
            (field, message)
        ),
        show_message=state["messages"].append,
        log_event=lambda name, payload=None: state["events"].append(
            (name, payload or {})
        ),
        record_exception=lambda exc, context: state["exceptions"].append(
            (exc, context)
        ),
        ensure_product_access=ensure_product_access,
        is_product_selectable=lambda _index: True,
        recent_products=lambda _category, _names: (),
        add_recent_product=lambda category, name: state["recent"].append(
            (category, name)
        ),
        is_custom_product=lambda _category, _name: False,
        resolve_product_image=lambda name: f"/images/{name}.png",
        on_add_custom_product=lambda: None,
        on_export_pdf=lambda: None,
        menu_factory=lambda *_args: None,
        is_compact=lambda: False,
        menu_text_color=lambda: (1, 1, 1, 1),
        divider_color=lambda: (0.5, 0.5, 0.5, 1),
        hints_enabled=lambda: True,
    )
    controller.view = _view()
    return controller, state


def test_freezing_tab_view_exposes_input_fields_in_keyboard_order():
    view = _view()

    assert view.input_fields == (
        view.mass_input,
        view.temp_start_input,
        view.temp_end_input,
        view.time_input,
    )


def test_token_product_can_be_selected_without_spending_and_shows_cost(monkeypatch):
    from types import SimpleNamespace

    controller, state = _controller()
    controller._is_product_selectable = lambda _index: False
    controller.select_category("Mieso")
    items = []
    controller._product_dialog_indexes = {"Szynka": 1}
    controller._product_results_list = SimpleNamespace(add_widget=items.append)
    module = ModuleType("kivymd.uix.list")
    module.OneLineListItem = SimpleNamespace
    monkeypatch.setitem(sys.modules, "kivymd.uix.list", module)
    controller._add_product_search_item("Szynka", 52)
    items[0].on_release()
    assert controller.selected_product == "Szynka"
    assert controller.view.calculate_button.text == "calculate_token"
    assert controller.last_results is None
    assert not state["messages"]
    controller._is_product_selectable = lambda _index: True
    controller.set_custom_product_available(True)
    assert controller.view.calculate_button.text == "calculate"


def test_freezing_controller_owns_product_and_mass_unit_state():
    controller, state = _controller()
    view = controller.view
    assert view is not None

    controller.select_category("Mieso")
    controller.select_product("Szynka")
    controller.toggle_mass_unit()

    assert controller.selected_category == "Mieso"
    assert controller.selected_product == "Szynka"
    assert controller.mass_unit == "t"
    assert view.category_button.text == "display:Mieso"
    assert view.product_button.text == "Szynka"
    assert view.product_button.disabled is False
    assert view.unit_button.text == "t"
    assert state["recent"] == [("Mieso", "Szynka")]
    assert view.product_image.source == "/images/Szynka.png"


@pytest.mark.parametrize(
    ("kg", "tonnes"),
    [
        ("100", "0.1"),
        ("1500,25", "1,50025"),
        ("0.001", "0.000001"),
        ("1000", "1"),
        ("", ""),
    ],
)
def test_mass_button_converts_quantity_in_both_directions(kg, tonnes):
    controller, state = _controller()
    view = controller.view
    view.mass_input.text = kg
    controller.toggle_mass_unit()
    assert (view.mass_input.text, view.unit_button.text) == (tonnes, "t")
    controller.toggle_mass_unit()
    assert (view.mass_input.text, view.unit_button.text) == (kg, "kg")
    assert not state["messages"]


@pytest.mark.parametrize("raw", ["-", "1,2.3", "-5", "0", "NaN", "1e9999"])
def test_invalid_mass_does_not_change_units_or_discard_input(raw):
    controller, state = _controller()
    view = controller.view
    view.mass_input.text = raw
    controller.toggle_mass_unit()
    assert (view.mass_input.text, view.unit_button.text, controller.mass_unit) == (raw, "kg", "kg")
    assert state["marked"][-1][0] is view.mass_input


def test_mass_conversion_keeps_job_result_without_another_access_request():
    controller, state = _controller()

    class MassField:
        # Match Kivy's synchronous text binding, including programmatic edits.
        _text = "100"

        @property
        def text(self):
            return self._text

        @text.setter
        def text(self, value):
            self._text = value
            controller.invalidate_results(self, value)

    controller.view = replace(controller.view, mass_input=MassField())
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    assert controller.calculate()
    original = controller.snapshot_for_job()
    events = list(state["events"])
    controller._ensure_product_access = lambda *_: pytest.fail("unexpected paid access")
    controller.toggle_mass_unit()
    converted = controller.snapshot_for_job()
    assert converted is not None
    assert converted == replace(original, id=converted.id, mass_unit="t")
    assert state["events"] == events
    controller.view.mass_input.text = "0,2"
    assert controller.snapshot_for_job() is None


def test_restoring_mass_unit_does_not_convert_the_previous_form():
    controller, _state = _controller()
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    assert controller.calculate()
    controller.set_mass_unit("t")
    assert controller.view.mass_input.text == "100"
    controller.set_mass_unit("kg")
    assert controller.snapshot_for_job() is None


def test_freezing_controller_displays_translated_product_but_keeps_canonical_name():
    controller, state = _controller(
        display_product=lambda name: {"Szynka": "Ham"}.get(name, name or "")
    )
    view = controller.view
    assert view is not None

    controller.select_category("Mieso")
    controller.select_product("Szynka")

    assert controller.selected_product == "Szynka"
    assert view.product_button.text == "Ham"
    assert state["recent"] == [("Mieso", "Szynka")]


def test_product_dialog_temporarily_disables_below_target_window_panning():
    controller, _state = _controller()
    window = _Window()
    search_field = _Widget()
    search_field.focus = True
    dialog = _Dialog()

    controller._begin_product_dialog_softinput_mode(window)
    controller._product_search_field = search_field
    controller._product_dialog = dialog

    assert window.softinput_mode == ""

    controller.close_product_dialog()

    assert window.softinput_mode == "below_target"
    assert search_field.focus is False
    assert dialog.dismissed is True


def test_freezing_controller_calculates_and_renders_result():
    controller, state = _controller()
    view = controller.view
    assert view is not None
    controller.select_category("Mieso")
    controller.select_product("Szynka")

    assert controller.calculate() is True

    results = controller.last_results
    assert results is not None
    assert results.inputs.masa_kg == 100
    assert view.calculation_note.text == "latent_heat_included"
    assert view.total_label.text.startswith("total_power(")
    assert all(stage.value_label.text.endswith(")") for stage in view.stages.values())
    assert [name for name, _payload in state["events"]] == [
        "calculation_started",
        "calculation_finished",
    ]


def test_result_note_follows_estimate_and_clears_with_result():
    controller, _state = _controller()
    view = controller.view
    assert view is not None
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    product = controller._catalog["Mieso"][0]
    controller._catalog["Mieso"][0] = replace(product, T_zam=None, wodaprocent=80)
    view.temp_end_input.text = "2"
    assert controller.calculate()
    assert "freezing_point_estimate_note(value=-0.75)" in view.calculation_note.text
    assert "latent_heat_excluded" in view.calculation_note.text
    controller.invalidate_results()
    assert view.calculation_note.text == ""


def test_offline_variant_uses_saved_product_after_catalog_update():
    controller, _state = _controller()
    view = controller.view
    assert view is not None
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    assert controller.calculate()
    variant_a = controller.snapshot_for_job()
    assert variant_a is not None

    original = controller._catalog["Mieso"][0]
    controller._catalog["Mieso"][0] = replace(original, c1=original.c1 * 2)
    view.mass_input.text = "200"
    controller.begin_job_variant("Komora 1", variant_a)
    assert controller.snapshot_for_job() is None
    assert float(view.mass_input.text) == 100
    view.time_input.text = "48"
    assert controller.calculate()
    variant_b = controller.snapshot_for_job()
    assert variant_b is not None
    assert variant_b.product.c1 == original.c1
    assert variant_b.results.P_total_kW == variant_a.results.P_total_kW / 2

    controller.end_job_variant()
    assert view.mass_input.text == "200"
    assert view.time_input.text == "24"


def test_calculating_variant_b_still_requires_product_access():
    controller, _state = _controller()
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    assert controller.calculate()
    variant_a = controller.snapshot_for_job()
    assert variant_a is not None

    controller.begin_job_variant("Komora 1", variant_a)
    requests = []
    controller._ensure_product_access = lambda cat, name, _callback: (
        requests.append((cat, name)) or False
    )
    assert not controller.calculate()
    assert requests == [("Mieso", "Szynka")]
    assert controller.snapshot_for_job() is None


def test_reselecting_the_product_in_b_uses_the_current_catalogue():
    controller, _state = _controller()
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    assert controller.calculate()
    variant_a = controller.snapshot_for_job()
    assert variant_a is not None
    controller._catalog["Mieso"][0] = replace(variant_a.product, c1=4.0)
    controller.begin_job_variant("Komora 1", variant_a)
    assert controller.calculate()

    controller.select_product("Szynka")
    assert controller.snapshot_for_job() is None
    assert controller.calculate()
    variant_b = controller.snapshot_for_job()
    assert variant_b is not None
    assert variant_b.product.c1 == 4.0


def test_failed_variant_retry_cannot_be_saved():
    controller, _state = _controller()
    view = controller.view
    assert view is not None
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    assert controller.calculate()
    variant_a = controller.snapshot_for_job()
    assert variant_a is not None
    controller.begin_job_variant("Komora 1", variant_a)
    assert controller.calculate()

    view.time_input.text = "0"
    assert not controller.calculate()
    assert controller.snapshot_for_job() is None


class _JobsView:
    def open_new(self, _snapshot, *, on_save):
        self.save_title = on_save

    def open_list(self, jobs, *, on_open, unreadable_ids):
        self.jobs = jobs
        self.open_job = on_open
        assert unreadable_ids == ()

    def open_detail(self, job, *, on_back, on_clone, on_export, on_edit_b=None):
        self.job = job
        self.back = on_back
        self.clone = lambda: on_clone(job)
        self.export = lambda: on_export(job)
        self.edit_b = None if on_edit_b is None else lambda: on_edit_b(job)


def _blank_calculator():
    from tpof.core import load_products

    calculator, state = _controller()
    calculator._catalog = load_products(ROOT / "assets" / "Table3.json")
    calculator._categories = list(calculator._catalog)
    for field in calculator.view.input_fields:
        field.text = ""
    calculator.refresh_texts()
    return calculator, state


def test_example_runs_a_real_free_calculation_without_adding_a_recent_selection():
    from tpof.mobile.catalog import _mobile_product_names
    from tpof.mobile.entitlements import FREE_PRODUCTS_PER_CATEGORY
    from tpof.mobile.i18n import translate

    calculator, state = _blank_calculator()
    calculator._translate = lambda key, **kwargs: translate("pl", key, **kwargs)
    view = calculator.view
    calls = []

    def free_only(category, product, publish):
        index = _mobile_product_names(calculator._catalog, category).index(product)
        assert index < FREE_PRODUCTS_PER_CATEGORY
        calls.append((category, product))
        publish()
        return True

    calculator._ensure_product_access = free_only
    assert view.example_button in view.job_actions.children
    assert calculator.run_example()
    assert calls == [("owoce", "Agrest")]
    assert tuple(field.text for field in view.input_fields) == ("100", "15", "-18", "8")
    assert calculator.last_results.P_total_kW == pytest.approx(1.3531909722)
    assert view.results_title_label.text == "Wynik przykładu"
    assert view.example_caption.text == "Agrest · 100 kg · 15 do -18 °C · 8 h"
    assert not view.job_save_button.disabled
    assert not state["recent"]
    assert view.example_button.disabled
    assert not calculator.run_example()
    assert len(calls) == 1
    view.scroll.scroll_y = 0
    calculator.clear_form()
    assert calculator.selected_category is None and calculator.last_results is None
    assert not view.example_button.disabled
    assert not view.example_caption.text and view.scroll.scroll_y == 1


def test_example_caption_tracks_language_and_disappears_on_edit():
    from tpof.mobile.i18n import translate

    calculator, _ = _blank_calculator()
    assert calculator.run_example()
    calculator._translate = lambda key, **kwargs: translate("en", key, **kwargs)
    calculator._display_product = lambda name: "Gooseberries"
    calculator.refresh_texts()
    assert calculator.view.example_caption.text == "Gooseberries · 100 kg · 15 to -18 °C · 8 h"
    calculator.view.time_input.text = "6"
    calculator.invalidate_results(calculator.view.time_input, "6")
    assert calculator.view.results_title_label.text == translate("en", "result")
    assert not calculator.view.example_caption.text


def test_example_refuses_a_moved_or_locked_product():
    calculator, state = _blank_calculator()
    calculator._catalog["owoce"].reverse()
    calculator._ensure_product_access = lambda *_: pytest.fail("unexpected token request")
    assert not calculator.run_example()
    assert calculator.selected_category is None and not state["events"]


def test_example_never_replaces_partial_inputs_or_a_variant():
    calculator, _ = _blank_calculator()
    calculator.view.time_input.text = "3,"
    calculator.invalidate_results(calculator.view.time_input, "3,")
    assert not calculator.run_example()
    assert calculator.view.time_input.text == "3,"
    calculator.clear_form()
    assert calculator.run_example()
    seed = calculator.snapshot_for_job()
    calculator.begin_job_variant("Z", seed)
    calculator.reset_inputs()
    assert not calculator.run_example()
    assert calculator.view.mass_input.text == ""


def _draft_session(tmp_path):
    from tpof.mobile.freezing_autosave import FreezingAutosave
    from tpof.mobile.freezing_draft import FreezingDraftStore
    from tpof.mobile.offline_jobs import CoolingJobStore
    from tpof.mobile.offline_jobs_controller import OfflineJobsController

    calculator, state = _blank_calculator()
    view = _JobsView()
    store = FreezingDraftStore(tmp_path / "draft.json")
    pending = []

    class Timer:
        def __init__(self, callback, delay):
            assert 0 < delay < 1
            self.callback = callback
            pending.append(self)

        def cancel(self):
            pending.remove(self)

    jobs = OfflineJobsController(
        store=CoolingJobStore(tmp_path / "jobs"), view=view, calculator=calculator,
        translate=lambda key: key, show_message=state["messages"].append, export=lambda _: None,
        on_variant_changed=lambda: autosave.flush(),
    )
    autosave = FreezingAutosave(calculator, jobs, store, schedule_once=Timer)
    autosave.start()
    return calculator, state, jobs, view, store, autosave, pending


def test_draft_debounces_input_and_restores_raw_text_without_charging(tmp_path):
    calc, _, _, _, store, autosave, pending = _draft_session(tmp_path)
    calc.select_category("owoce")
    calc.select_product("Agrest")
    calc.toggle_mass_unit()
    for field, raw in zip(calc.view.input_fields, ("0,1", "12,", "-", "")):
        field.text = raw
        calc.invalidate_results(field, raw)
    assert len(pending) == 1 and store.load() is None
    pending[0].callback(0)
    assert store.load().main.fields == ("0,1", "12,", "-", "")
    calc.view.time_input.text = "6"
    calc.invalidate_results(calc.view.time_input, "6")
    autosave.flush()
    assert not pending
    new, state, _, _, store, autosave, pending = _draft_session(tmp_path)
    assert new.mass_unit == "t" and new.selected_product == "Agrest"
    assert tuple(f.text for f in new.view.input_fields) == ("0,1", "12,", "-", "6")
    assert not state["events"] and not state["recent"] and not pending
    assert new.snapshot_for_job() is None and new.view.job_save_button.disabled
    assert new.view.form_notice.text == "form_restored"
    assert not new.run_example()
    new.clear_form()
    assert store.load() is None and not pending
    assert not _draft_session(tmp_path)[0].view.example_button.disabled


def test_completed_example_and_successful_calculations_leave_no_history(tmp_path):
    calc, _, _, _, store, autosave, pending = _draft_session(tmp_path)
    assert calc.run_example()
    autosave.flush()
    assert not store.path.exists()
    calc.view.time_input.text = "6"
    calc.invalidate_results(calc.view.time_input, "6")
    autosave.flush()
    assert store.load() is not None
    assert calc.calculate()
    assert not pending and not store.path.exists()


def test_draft_recovers_b_and_cancel_returns_to_previous_unfinished_form(tmp_path):
    calc, _, jobs, view, store, autosave, _ = _draft_session(tmp_path)
    assert calc.run_example()
    jobs.save_calculation()
    view.save_title("Agrest 01")
    original = view.job
    calc.view.mass_input.text = "25,"
    calc.invalidate_results(calc.view.mass_input, "25,")
    view.clone()
    calc.view.time_input.text = "3,"
    calc.invalidate_results(calc.view.time_input, "3,")
    autosave.flush()
    assert store.load().variant.form.fields[-1] == "3,"
    calc, state, jobs, view, store, _, _ = _draft_session(tmp_path)
    assert "Agrest 01" in calc.view.job_draft_label.text
    assert calc.view.time_input.text == "3," and calc.last_results is None
    assert not state["events"]
    jobs.open_jobs()
    assert view.job == original
    assert calc.view.mass_input.text == "25,"
    assert store.load().variant is None


def test_failed_autosave_does_not_break_calculation_and_retries(tmp_path, monkeypatch):
    calc, _, _, _, store, autosave, _ = _draft_session(tmp_path)
    calc.select_category("owoce")
    with monkeypatch.context() as patch:
        def fail(_draft):
            raise OSError("storage full")
        patch.setattr(store, "save", fail)
        autosave.flush()
        assert calc.view.form_notice.text == "form_save_failed"
    autosave.flush()
    assert store.load().main.category == "owoce"
    assert not calc.view.form_notice.text


def test_missing_product_restores_inputs_and_requires_a_new_selection(tmp_path):
    from tpof.mobile.freezing_draft import FreezingDraft, FreezingDraftStore, FreezingForm

    record = FreezingForm("owoce", "Removed", "t", ("1,", "5", "-2", ""))
    FreezingDraftStore(tmp_path / "draft.json").save(FreezingDraft(record))
    calc, state, _, _, store, autosave, _ = _draft_session(tmp_path)
    assert calc.selected_category == "owoce" and calc.selected_product is None
    assert calc.view.form_notice.text == "form_missing_product"
    assert store.load().main == replace(record, product=None)
    assert not state["events"]
    calc.view.time_input.text = "7"
    autosave.start()
    assert calc.view.time_input.text == "7"


def test_newer_b_is_not_replaced_by_a_stale_autosave(tmp_path):
    from tpof.mobile.offline_jobs import CoolingJobStore

    calc, _, jobs, view, _, autosave, _ = _draft_session(tmp_path)
    assert calc.run_example()
    jobs.save_calculation()
    view.save_title("Agrest 01")
    view.clone()
    calc.view.time_input.text = "5,"
    autosave.flush()
    job_store = CoolingJobStore(tmp_path / "jobs")
    saved = job_store.save_b(view.job.id, view.job.variant_a)
    calc, _, _, _, store, _, _ = _draft_session(tmp_path)
    assert calc.view.form_notice.text == "form_variant_changed"
    assert store.load().variant is None
    assert calc.last_results is None
    assert job_store.load(saved.id) == saved


def test_jobs_flow_saves_a_and_b_and_exports_the_saved_job(tmp_path):
    from tpof.mobile.offline_jobs import CoolingJobStore
    from tpof.mobile.offline_jobs_controller import OfflineJobsController

    calculator, _state = _controller()
    assert calculator.view is not None
    view = _JobsView()
    messages = []
    exports = []

    def controller():
        return OfflineJobsController(
            store=CoolingJobStore(tmp_path), view=view, calculator=calculator,
            translate=lambda key: key, show_message=messages.append, export=exports.append,
        )

    calculator.select_category("Mieso")
    calculator.select_product("Szynka")
    assert calculator.calculate()
    controller().save_calculation()
    assert view.save_title("Komora 1") is None
    saved_a = view.job.variant_a
    assert view.job.variant_b is None

    jobs = controller()
    jobs.open_jobs()
    view.open_job(view.jobs[0])
    view.clone()
    assert calculator.snapshot_for_job() is None
    calculator.view.time_input.text = "48"
    assert calculator.calculate()
    jobs.save_calculation()
    assert view.job.variant_b.inputs.czas_h == 48
    assert view.job.variant_a == saved_a
    saved_job = view.job

    view.clone()
    calculator.view.time_input.text = "0"
    assert not calculator.calculate()
    jobs.save_calculation()
    assert messages == ["job_calculate_first"]
    jobs.open_jobs()
    assert view.job == saved_job
    view.export()
    assert exports == [CoolingJobStore(tmp_path).load(saved_job.id)]


def _saved_job_session(tmp_path):
    from tpof.core import FreezingInputs, calculate_freezing
    from tpof.mobile.offline_jobs import CoolingJobStore, CoolingSnapshot
    from tpof.mobile.offline_jobs_controller import OfflineJobsController

    calculator, _state = _controller()
    assert calculator.view is not None
    calculator.select_category("Mieso")
    calculator.select_product("Szynka")
    assert calculator.calculate()
    variant_a = calculator.snapshot_for_job()
    assert variant_a is not None
    variant_b_product = replace(variant_a.product, nazwa="Łopatka", c1=3.7)
    variant_b_results = calculate_freezing(
        FreezingInputs(masa_kg=1500, T_pocz_C=7, T_konc_C=-24, czas_h=36),
        variant_b_product,
    )
    variant_b = CoolingSnapshot.from_results(variant_b_results, source="custom", mass_unit="t")
    store = CoolingJobStore(tmp_path)
    job = store.create("Komora 2", variant_a)
    view = _JobsView()
    messages, exports = [], []
    job_controller = OfflineJobsController(
        store=store, view=view, calculator=calculator, translate=lambda key: key,
        show_message=messages.append, export=exports.append,
    )
    job_controller.open_jobs()
    view.open_job(view.jobs[0])
    return calculator, store, job, variant_b, view, job_controller, messages, exports


def test_edit_saved_b_seeds_its_product_units_and_replaces_only_b(tmp_path):
    calculator, store, job, variant_b, view, jobs, _messages, exports = _saved_job_session(tmp_path)
    assert calculator.view is not None
    ordinary_result = calculator.last_results
    ordinary_time = calculator._calculated_at
    assert view.edit_b is not None
    view.edit_b()  # Even a stale callback for an A-only job must leave the form alone.
    assert calculator.last_results == ordinary_result

    old_b = store.save_b(job.id, variant_b)
    jobs.open_jobs()
    view.open_job(view.jobs[0])
    assert view.edit_b is not None

    view.edit_b()
    assert calculator.selected_product == "Łopatka"
    assert calculator.mass_unit == "t"
    assert float(calculator.view.mass_input.text) == 1.5
    assert float(calculator.view.temp_start_input.text) == 7
    assert float(calculator.view.temp_end_input.text) == -24
    assert float(calculator.view.time_input.text) == 36
    assert calculator.snapshot_for_job() is None
    assert calculator.view.job_save_button.disabled
    assert calculator.view.job_save_button.text == "job_save_b_changes"
    assert "job_saved_product(variant=B)" in calculator.view.job_draft_label.text

    calculator.view.time_input.text = "40"
    view.clone()  # A duplicate action during the active edit must not re-seed it.
    assert calculator.view.time_input.text == "40"
    assert calculator.calculate()
    jobs.save_calculation()

    saved = type(store)(tmp_path).load(job.id)
    assert saved.variant_a == old_b.variant_a
    assert saved.variant_b is not None and saved.variant_b.id != variant_b.id
    assert saved.variant_b.inputs.czas_h == 40
    assert saved.variant_b.product == variant_b.product
    assert saved.variant_b.source == "custom"
    assert saved.variant_b.mass_unit == "t"
    assert calculator.selected_product == "Szynka"
    assert calculator.mass_unit == "kg"
    assert calculator.last_results == ordinary_result
    assert calculator._calculated_at == ordinary_time
    view.export()
    assert exports == [saved]

    view.clone()
    assert calculator.selected_product == "Szynka"
    assert float(calculator.view.time_input.text) == old_b.variant_a.inputs.czas_h


def test_cancel_edit_b_and_restart_keep_previous_saved_variants(tmp_path):
    from tpof.mobile.offline_jobs import CoolingJobStore
    from tpof.mobile.offline_jobs_controller import OfflineJobsController

    calculator, store, job, variant_b, view, jobs, messages, _exports = _saved_job_session(tmp_path)
    saved = store.save_b(job.id, variant_b)
    jobs.open_jobs()
    view.open_job(view.jobs[0])
    assert view.edit_b is not None
    view.edit_b()
    assert calculator.view is not None

    calculator._ensure_product_access = lambda *_args: False
    calculator.view.time_input.text = "50"
    assert not calculator.calculate()
    calculator.select_product("Szynka")
    assert calculator.view.job_save_button.text == "job_save_b_changes"
    assert "job_saved_product" not in calculator.view.job_draft_label.text
    jobs.save_calculation()
    assert messages == ["job_calculate_first"]
    jobs.open_jobs()  # The calculator's Cancel B action.

    assert view.job == saved
    assert calculator.selected_product == "Szynka"
    assert calculator.mass_unit == "kg"

    view.edit_b()
    calculator.view.time_input.text = "54"
    fresh_calculator, _state = _controller()
    fresh_view = _JobsView()
    restarted = OfflineJobsController(
        store=CoolingJobStore(tmp_path), view=fresh_view, calculator=fresh_calculator,
        translate=lambda key: key, show_message=messages.append, export=lambda _job: None,
    )
    restarted.open_jobs()
    fresh_view.open_job(fresh_view.jobs[0])

    assert fresh_view.job == saved


def test_edit_b_save_failure_keeps_draft_for_retry_without_new_access(tmp_path, monkeypatch):
    from tpof.mobile.offline_jobs import CoolingJobError

    calculator, store, job, variant_b, view, jobs, messages, _exports = _saved_job_session(tmp_path)
    saved = store.save_b(job.id, variant_b)
    jobs.open_jobs()
    view.open_job(view.jobs[0])
    assert view.edit_b is not None
    view.edit_b()
    assert calculator.view is not None
    assert calculator.snapshot_for_job() is None
    access_requests = []

    def grant_access(category, name, publish):
        access_requests.append((category, name))
        publish()
        return True

    def fail_save(*_args):
        raise CoolingJobError("Storage unavailable")

    calculator._ensure_product_access = grant_access
    calculator.view.time_input.text = "42"
    assert calculator.calculate()
    with monkeypatch.context() as failed_save:
        failed_save.setattr(store, "save_b", fail_save)
        jobs.save_calculation()

    assert messages == ["job_save_failed"]
    assert type(store)(tmp_path).load(job.id) == saved
    assert calculator.selected_product == "Łopatka"
    assert not calculator.view.job_save_button.disabled
    assert access_requests == [("Mieso", "Łopatka")]

    jobs.save_calculation()
    assert access_requests == [("Mieso", "Łopatka")]
    assert store.load(job.id).variant_b.inputs.czas_h == 42
    assert calculator.selected_product == "Szynka"


@pytest.mark.parametrize("kg", ["1001", "1000.0001", "0.007"])
def test_identical_batch_has_identical_results_after_unit_change_and_reloading_b(kg):
    calculator, _state = _controller()
    calculator.select_category("Mieso")
    calculator.select_product("Szynka")
    calculator.view.mass_input.text = kg
    assert calculator.calculate()
    original = calculator.last_results
    calculator.toggle_mass_unit()
    assert calculator.calculate()
    assert calculator.last_results == original
    seed = calculator.snapshot_for_job()
    calculator.begin_job_variant("Test", seed, source_variant="B")
    assert calculator.calculate()
    assert calculator.last_results == original


def test_freezing_controller_converts_tonnes_to_kilograms():
    controller, _state = _controller()
    view = controller.view
    assert view is not None
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    controller.set_mass_unit("t")
    view.mass_input.text = "1,5"

    assert controller.calculate() is True
    assert controller.last_results is not None
    assert controller.last_results.inputs.masa_kg == 1500


def test_freezing_controller_rejects_missing_selection():
    controller, state = _controller()
    view = controller.view
    assert view is not None

    assert controller.calculate() is False

    assert controller.last_results is None
    assert view.category_error_line.opacity == 1
    assert view.product_error_line.opacity == 1
    assert view.scroll.scroll_y == 1
    assert state["messages"][-1] == "pick_product_error"


def test_invalid_freezing_input_does_not_request_paid_access():
    controller, _state = _controller()
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    access_requests = []
    controller._ensure_product_access = lambda *args: access_requests.append(args) or True
    controller.view.mass_input.text = ""

    assert controller.calculate() is False
    assert access_requests == []


def test_selecting_another_product_clears_the_exportable_result():
    controller, _state = _controller()
    products = controller._catalog["Mieso"]
    products.append(replace(products[0], nazwa="Kurczak"))
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    assert controller.calculate()

    controller.select_product("Kurczak")

    assert controller.last_results is None
    assert controller.view.total_label.text == controller.total_text()


def test_failed_retry_clears_the_exportable_result():
    controller, _state = _controller()
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    assert controller.calculate()
    controller.view.mass_input.text = ""

    assert controller.calculate() is False
    assert controller.last_results is None


def test_missing_thermal_data_shows_a_message_before_paid_access():
    controller, state = _controller()
    products = controller._catalog["Mieso"]
    products[0] = replace(products[0], c1=None)
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    access_requests = []
    controller._ensure_product_access = lambda *args: access_requests.append(args) or True

    assert controller.calculate() is False
    assert controller.last_results is None
    assert state["messages"][-1] == "missing_thermal_data(parameters=c1)"
    assert access_requests == []


def test_freezing_controller_rejects_temperature_below_absolute_zero():
    controller, state = _controller()
    view = controller.view
    assert view is not None
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    view.temp_end_input.text = "-274"

    assert controller.calculate() is False

    assert controller.last_results is None
    assert state["marked"][-1][0] is view.temp_end_input
    assert state["marked"][-1][1].startswith("temperature_error_absolute(")
    assert state["messages"][-1].startswith("temperature_error_absolute(")


def test_freezing_controller_stops_when_product_access_is_denied():
    controller, state = _controller(access=False)
    controller.select_category("Mieso")
    controller.select_product("Szynka")

    assert controller.calculate() is False

    assert controller.last_results is None
    assert [name for name, _payload in state["events"]] == [
        "calculation_started"
    ]


def test_freezing_controller_resets_inputs_and_results():
    controller, _state = _controller()
    view = controller.view
    assert view is not None
    controller.select_category("Mieso")
    controller.select_product("Szynka")
    assert controller.calculate() is True

    controller.reset_inputs()

    assert [field.text for field in view.input_fields] == ["", "", "", ""]
    assert controller.last_results is None
    assert view.total_label.text == "total_power(value=—)"
    assert all(stage.bar.value == 0 for stage in view.stages.values())
    assert all(stage.bar.color[-1] == 0 for stage in view.stages.values())
    assert all(stage.value_label.text == "—" for stage in view.stages.values())

    for field, value in zip(
        view.input_fields,
        ("100", "5", "-18", "24"),
        strict=True,
    ):
        field.text = value
    assert controller.calculate() is True
    assert all(
        stage.bar.color[-1] == 1 for stage in view.stages.values()
    )


def test_freezing_controller_refreshes_localized_text_and_theme():
    controller, state = _controller()
    view = controller.view
    assert view is not None

    controller.refresh_texts()
    controller.apply_theme()

    assert view.product_title_label.text == "product"
    assert view.mass_input.hint_text == "mass"
    assert view.calculate_button.text == "calculate"
    assert (view.category_button, "primary") in state["styled"]
    assert (view.pdf_button, "ice") in state["styled"]
    assert (view.clear_button, "dark") in state["styled"]


def test_picker_label_wraps_in_its_column_when_the_preview_moves():
    from types import SimpleNamespace

    from tpof.mobile.tabs.freezing_view import _wrap_picker_text

    events = {}
    field = SimpleNamespace(width=148, bind=events.update)
    button = SimpleNamespace(padding=[6, 0, 6, 0], lbl_txt=SimpleNamespace())
    _wrap_picker_text(field, button)
    assert button.lbl_txt.text_size == (136, None)
    events["width"](field, 280)
    assert button.lbl_txt.text_size == (268, None)


def test_freezing_controller_applies_responsive_layout(monkeypatch):
    fake_kivy = ModuleType("kivy")
    fake_metrics = ModuleType("kivy.metrics")
    fake_metrics.dp = lambda value: value
    fake_kivy.metrics = fake_metrics
    monkeypatch.setitem(sys.modules, "kivy", fake_kivy)
    monkeypatch.setitem(sys.modules, "kivy.metrics", fake_metrics)

    controller, _state = _controller()
    view = controller.view
    assert view is not None
    metrics = compute_metrics(
        lambda value: value,
        412,
        800,
        hints_enabled=True,
    )

    controller.apply_layout(metrics)

    assert view.content.padding == [16, 20, 16, 30]
    assert view.product_body.orientation == "horizontal"
    for picker in (view.category_button, view.product_button):
        assert picker._min_height == metrics["button_h"] >= 48
    _, top, _, bottom = view.product_controls.padding
    assert top == bottom
    assert (
        top + view.category_field_box.height + view.product_controls.spacing
        + view.product_field_box.height + bottom == metrics["product_controls_h"]
    )
    assert view.product_card.height == metrics["product_card_h"]
    assert view.mass_input.height == metrics["field_h"]
    assert view.results_card.height == metrics["results_h"]
    assert view.product_hint_label.opacity == 1
    assert view.stages["schladzanie"].icon_chip.width == metrics["stage_icon_w"]


def test_freezing_controller_stacks_actions_for_large_text(monkeypatch):
    fake_kivy = ModuleType("kivy")
    fake_metrics = ModuleType("kivy.metrics")
    fake_metrics.dp = lambda value: value
    fake_kivy.metrics = fake_metrics
    monkeypatch.setitem(sys.modules, "kivy", fake_kivy)
    monkeypatch.setitem(sys.modules, "kivy.metrics", fake_metrics)

    controller, _state = _controller()
    view = controller.view
    assert view is not None
    metrics = compute_metrics(
        lambda value: value,
        412,
        800,
        hints_enabled=True,
        font_scale=2.0,
    )

    controller.apply_layout(metrics)

    assert view.product_body.orientation == "vertical"
    assert view.action_row.orientation == "vertical"
    assert view.action_row.height == metrics["action_h"]
    assert view.calculate_button._min_height == metrics["action_button_h"]
    view.total_label.texture_size = (280, 82)
    view.example_caption.height = 65
    controller.fit_total_area()
    assert view.total_area.height >= 147
    assert view.results_card.height - view.total_area.height == metrics["results_h"] - metrics["total_h"]
    view.example_caption.height = 0
    controller.fit_total_area()
    assert view.results_card.height == metrics["results_h"]
    assert view.temp_start_input.hint_text == "temperature_start_short"
    assert view.temp_end_input.hint_text == "temperature_end_short"
    assert all(
        button.size_hint_x == 1
        for button in (
            view.calculate_button,
            view.pdf_button,
            view.clear_button,
        )
    )
