"""Result presentation and reset behavior for the mobile freezing tab."""

from __future__ import annotations

from collections.abc import Callable

from tpof.core import FreezingResults
from tpof.core.formatters import includes_latent_heat
from tpof.mobile.constants import STAGE_COLORS
from tpof.mobile.tabs.freezing_view import FreezingTabView


class FreezingResultsPresentationMixin:
    """Render and clear freezing results without owning calculations."""

    _translate: Callable[..., str]
    _display_product: Callable[[str | None], str]
    clear_validation: Callable[[], None]
    refresh_job_actions: Callable[[], None]
    form_changed: Callable[..., None]

    last_results: FreezingResults | None
    view: FreezingTabView | None
    _converting_mass = False
    _example_active = False

    def total_text(self, total: float | None = None) -> str:
        value = "—" if total is None else f"{total:.2f}"
        return self._translate("total_power", value=value)

    def render_results(
        self,
        results: FreezingResults,
        *,
        scroll: bool = True,
    ) -> None:
        if self.view is None:
            return
        total = results.P_total_kW or 0.0
        self.view.total_label.text = self.total_text(total)
        if self._example_active:
            data = results.inputs
            self.view.results_title_label.text = self._translate("example_result")
            self.view.example_caption.text = self._translate(
                "example_caption", product=self._display_product(results.produkt.nazwa),
                mass=data.masa_kg, start=data.T_pocz_C, end=data.T_konc_C, hours=data.czas_h,
            )
        notes = []
        if results.T_zam_szacunkowy:
            notes.append(self._translate(
                "freezing_point_estimate_note", value=f"{results.T_zam_uzyte_C:.2f}"
            ))
        notes.append(self._translate(
            "latent_heat_included" if includes_latent_heat(results) else "latent_heat_excluded"
        ))
        self.view.calculation_note.text = " ".join(notes)
        values = {
            "schladzanie": results.P_schladzanie_kW,
            "zamrozenie": results.P_zamrozenie_kW,
            "domrozenie": results.P_domrozenie_kW,
        }
        for key, value in values.items():
            percent = (value / total * 100.0) if total > 0 else 0.0
            stage = self.view.stages[key]
            stage.bar.color = STAGE_COLORS[key]
            stage.bar.value = percent
            stage.value_label.text = f"{value:.2f} kW ({percent:.0f}%)"
        if scroll:
            try:
                from kivy.metrics import dp

                target = self.view.results_card
                if self._example_active and target.height + dp(24) > self.view.scroll.height:
                    target = self.view.total_area
                self.view.scroll.scroll_to(target, padding=12, animate=True)
            except Exception:  # pragma: no cover - cosmetic only
                pass

    def invalidate_results(self, *args: object) -> None:
        """Discard the previous calculation when its inputs change."""
        # Kivy emits a text event even when only the displayed unit changes.
        if self._converting_mass and args and self.view and args[0] is self.view.mass_input:
            return
        if self.last_results is not None:
            self.clear_results()
        if args:
            self.form_changed()

    def clear_results(self) -> None:
        self.last_results = None
        self._example_active = False
        self.refresh_job_actions()
        if self.view is None:
            return
        self.view.total_label.text = self.total_text()
        self.view.results_title_label.text = self._translate("result")
        self.view.example_caption.text = ""
        self.view.calculation_note.text = ""
        for key, stage in self.view.stages.items():
            stage.bar.value = 0
            # KivyMD 1.2 can leave the last progress-fill texture visible on
            # Android after assigning an exact zero. Hiding the fill color
            # guarantees an empty bar; render_results restores its stage color.
            stage.bar.color = (*STAGE_COLORS[key][:3], 0)
            stage.value_label.text = "—"

    def reset_inputs(self) -> None:
        if self.view is not None:
            for field in self.view.input_fields:
                field.text = ""
        self.clear_results()
        self.clear_validation()
