"""Seed variant B in the calculator and restore the previous form on return."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from tpof.core import FreezingResults
from tpof.mobile.offline_jobs import CoolingSnapshot
from tpof.mobile.tabs.freezing_view import FreezingTabView
from tpof.mobile.validation import convert_mass_text


@dataclass(frozen=True)
class _CalculationForm:
    category: str | None
    product: str | None
    mass_unit: str
    fields: tuple[str, ...]
    results: FreezingResults | None = None
    calculated_at: datetime | None = None


class FreezingJobDraftMixin:
    """Keep a variant B draft distinct from the ordinary calculator form."""

    view: FreezingTabView | None
    selected_category: str | None
    selected_product: str | None
    mass_unit: str
    last_results: FreezingResults | None
    _translate: Callable[..., str]
    _resolve_product_image: Callable[[str], str | None]
    _is_custom_product: Callable[[str, str], bool]
    set_mass_unit: Callable[[str], None]
    show_product_image: Callable[[str | None], None]
    clear_results: Callable[[], None]
    clear_validation: Callable[[], None]
    refresh_texts: Callable[[], None]

    _form_before_job: _CalculationForm | None = None
    _job_seed: CoolingSnapshot | None = None
    _job_title: str | None = None
    _job_source_variant: Literal["A", "B"] | None = None
    _calculated_at: datetime | None = None

    def begin_job_variant(
        self, title: str, seed: CoolingSnapshot, *, source_variant: Literal["A", "B"] = "A",
    ) -> None:
        view = self.view
        if view is None:
            return
        self._form_before_job = _CalculationForm(
            self.selected_category,
            self.selected_product,
            self.mass_unit,
            tuple(field.text for field in view.input_fields),
            self.last_results,
            self._calculated_at,
        )
        self._job_title = title
        self._job_seed = seed
        self._job_source_variant = source_variant
        product = seed.product
        inputs = seed.inputs
        mass = str(inputs.masa_kg)
        if seed.mass_unit == "t":
            mass = convert_mass_text(mass, to_tonnes=True)
        self._set_job_form(_CalculationForm(
            product.kategoria,
            product.nazwa,
            seed.mass_unit,
            tuple(str(value) for value in (mass, inputs.T_pocz_C, inputs.T_konc_C, inputs.czas_h)),
        ))
        view.scroll.scroll_y = 1

    def end_job_variant(self) -> None:
        form = self._form_before_job
        if form is None:
            return
        self._form_before_job = None
        self._job_seed = None
        self._job_title = None
        self._job_source_variant = None
        self._set_job_form(form)

    def _set_job_form(self, form: _CalculationForm) -> None:
        view = self.view
        if view is None:
            return
        self.clear_results()
        self.clear_validation()
        self.selected_category = form.category
        self.selected_product = form.product
        view.product_button.disabled = form.category is None
        self.set_mass_unit(form.mass_unit)
        for field, value in zip(view.input_fields, form.fields):
            field.text = value
        self.show_product_image(self._resolve_product_image(form.product) if form.product else None)
        self.last_results = form.results
        self._calculated_at = form.calculated_at
        self.refresh_texts()

    def _forget_job_product(self) -> bool:
        had_seed = self._job_seed is not None
        self._job_seed = None
        self.refresh_job_actions()
        return had_seed

    def snapshot_for_job(self) -> CoolingSnapshot | None:
        results = self.last_results
        if results is None:
            return None
        product = results.produkt
        seed = self._job_seed
        source = seed.source if seed else (
            "custom" if self._is_custom_product(product.kategoria, product.nazwa) else "catalog"
        )
        return CoolingSnapshot.from_results(
            results,
            source=source,
            mass_unit="t" if self.mass_unit == "t" else "kg",
            calculated_at=self._calculated_at,
        )

    def _note_successful_job_calculation(self) -> None:
        self._calculated_at = datetime.now(timezone.utc)
        self.refresh_job_actions()

    def refresh_job_actions(self) -> None:
        view = self.view
        if view is None:
            return
        drafting = self._job_title is not None
        view.job_open_button.text = self._translate("job_cancel_b" if drafting else "jobs")
        if self._job_source_variant == "B":
            save_key = "job_save_b_changes"
        else:
            save_key = "job_save_b" if drafting else "job_save_a"
        view.job_save_button.text = self._translate(save_key)
        view.job_save_button.disabled = self.last_results is None
        view.job_draft_label.text = (
            self._translate("job_draft_title", title=self._job_title) if drafting else ""
        )
        if self._job_seed is not None:
            view.job_draft_label.text += "\n" + self._translate(
                "job_saved_product", variant=self._job_source_variant,
            )
