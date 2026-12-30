"""Validation and calculation workflow for the mobile freezing tab."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from math import isfinite
from typing import Any, Protocol, cast

from tpof.core import (
    FreezingInputs,
    FreezingResults,
    MissingThermalDataError,
    Product,
    calculate_freezing,
    find_product,
)
from tpof.mobile.catalog import _mobile_product_names
from tpof.mobile.constants import (
    ABSOLUTE_ZERO_C,
    TEMP_HIGH_ERROR_C,
    TEMP_HIGH_STRONG_WARNING_C,
    TEMP_HIGH_WARNING_C,
    TEMP_LOW_STRONG_WARNING_C,
    TEMP_LOW_WARNING_C,
)
from tpof.mobile.entitlements import FREE_PRODUCTS_PER_CATEGORY
from tpof.mobile.freezing_draft import FreezingForm
from tpof.mobile.tabs.freezing_job_draft import EMPTY_FORM, FreezingJobDraftMixin
from tpof.mobile.tabs.freezing_view import FreezingTabView
from tpof.mobile.validation import convert_mass_text, parse_mass_kg

log = logging.getLogger(__name__)


class _FreezingResultsPresenter(Protocol):
    def render_results(
        self,
        results: FreezingResults,
        *,
        scroll: bool = True,
    ) -> None: ...


class FreezingCalculationWorkflowMixin(FreezingJobDraftMixin):
    """Own form validation and orchestration of a freezing calculation."""

    _catalog: dict[str, list[Product]]
    _translate: Callable[..., str]
    _clear_field_error: Callable[[Any], None]
    _mark_field_error: Callable[[Any, str | None], None]
    _display_mass_unit: Callable[[str], None]
    _converting_mass: bool
    _example_active: bool
    _show_message: Callable[[str], None]
    _announce_result: Callable[[str], bool]
    _log_event: Callable[[str, Mapping[str, object] | None], None]
    _record_exception: Callable[[BaseException, str], None]
    _ensure_product_access: Callable[[str, str, Callable[[], None]], bool]
    _is_custom_product: Callable[[str, str], bool]
    clear_results: Callable[[], None]
    reset_inputs: Callable[[], None]
    invalidate_results: Callable[..., None]

    selected_category: str | None
    selected_product: str | None
    mass_unit: str
    last_results: FreezingResults | None
    view: FreezingTabView | None

    def run_example(self) -> bool:
        """Use the ordinary calculation path, but never offer a paid example."""
        if self.view is None or self._job_title is not None or self.current_form() != EMPTY_FORM:
            return False
        category, product = "owoce", "Agrest"
        free = _mobile_product_names(self._catalog, category)[:FREE_PRODUCTS_PER_CATEGORY]
        if product not in free or self._is_custom_product(category, product):
            self._show_message(self._translate("example_unavailable"))
            return False
        self._set_form(FreezingForm(category, product, "kg", ("100", "15", "-18", "8")))
        self._example_active = True
        return self.calculate()

    def clear_form(self) -> None:
        if self._job_title is None:
            self._set_form(EMPTY_FORM)
            if self.view is not None:
                self.view.scroll.scroll_y = 1
        else:
            # Clearing inputs is distinct from cancelling the B editor.
            self.reset_inputs()
        self.form_changed(immediate=True)

    def restore_form(self, form: FreezingForm) -> None:
        category = form.category if form.category in self._catalog else None
        product = form.product
        if category is None or product not in _mobile_product_names(self._catalog, category):
            product = None
        self._set_form(FreezingForm(category, product, form.mass_unit, form.fields))
        missing = category != form.category or product != form.product
        self.set_form_notice("form_missing_product" if missing else "form_restored")

    def restore_variant_fields(self, form: FreezingForm, *, use_seed: bool) -> None:
        if use_seed:
            self._set_form(form)
            self.set_form_notice("form_restored")
        else:
            self._forget_job_product()
            self.restore_form(form)

    def toggle_mass_unit(self) -> None:
        """Convert the displayed value without rerunning a paid calculation."""
        unit = "t" if self.mass_unit == "kg" else "kg"
        if self.view is None or not self.view.mass_input.text.strip():
            self.set_mass_unit(unit)
            self.form_changed()
            return
        field = self.view.mass_input
        try:
            text = convert_mass_text(field.text, to_tonnes=unit == "t")
        except ValueError:
            message = self._translate("invalid_field", name=self._translate("field_mass"))
            self._mark_field_error(field, message)
            return
        self._clear_field_error(field)
        self._converting_mass = True
        try:
            field.text = text
        finally:
            self._converting_mass = False
        self._display_mass_unit(unit)
        self.form_changed()

    def clear_validation(self) -> None:
        if self.view is None:
            return
        self.view.category_error_line.opacity = 0
        self.view.product_error_line.opacity = 0
        for field in self.view.input_fields:
            self._clear_field_error(field)

    def _parse_required_field(self, field: Any, name_key: str) -> float:
        name = self._translate(name_key)
        raw = (getattr(field, "text", "") or "").strip()
        if not raw:
            self._mark_field_error(field, None)
            raise ValueError(self._translate("invalid_field", name=name))
        try:
            value = float(raw.replace(",", "."))
            if not isfinite(value):
                raise ValueError("Non-finite value")
            return value
        except (TypeError, ValueError, AttributeError) as exc:
            message = self._translate("invalid_field", name=name)
            self._mark_field_error(field, message)
            raise ValueError(message) from exc

    def temperature_warning(self, field_name: str, value: float) -> str | None:
        if value >= TEMP_HIGH_STRONG_WARNING_C:
            return self._translate(
                "temperature_warning_high_strong",
                field=field_name,
                value=value,
            )
        if value >= TEMP_HIGH_WARNING_C:
            return self._translate(
                "temperature_warning_high",
                field=field_name,
                value=value,
            )
        if value <= TEMP_LOW_STRONG_WARNING_C:
            return (
                self._translate(
                    "temperature_warning_low_strong",
                    field=field_name,
                    value=value,
                )
                + " "
                + self._translate("temperature_warning_co2")
            )
        if value <= TEMP_LOW_WARNING_C:
            return self._translate(
                "temperature_warning_low",
                field=field_name,
                value=value,
            )
        return None

    def validate_temperature(
        self,
        field: Any,
        field_name: str,
        value: float,
    ) -> str | None:
        if value < ABSOLUTE_ZERO_C:
            message = self._translate(
                "temperature_error_absolute",
                field=field_name,
            )
            self._mark_field_error(field, message)
            raise ValueError(message)
        if value > TEMP_HIGH_ERROR_C:
            message = self._translate(
                "temperature_error_high",
                field=field_name,
                limit=TEMP_HIGH_ERROR_C,
            )
            self._mark_field_error(field, message)
            raise ValueError(message)
        return self.temperature_warning(field_name, value)

    def calculate(self) -> bool:
        """Validate the form, calculate freezing demand and render the result."""

        if self.view is None:
            return False
        self.invalidate_results()
        self.clear_validation()
        self._log_event("calculation_started", {"calculator": "freezing"})
        try:
            if not self.selected_category:
                self.view.category_error_line.opacity = 1
                self.view.product_error_line.opacity = 1
                self.view.scroll.scroll_y = 1
                self._show_message(self._translate("pick_product_error"))
                return False
            if not self.selected_product:
                self.view.product_error_line.opacity = 1
                self.view.scroll.scroll_y = 1
                self._show_message(self._translate("pick_product_error"))
                return False
            product = self._job_seed.product if self._job_seed else find_product(
                self._catalog,
                self.selected_category,
                self.selected_product,
            )
            if product is None:
                self.view.product_error_line.opacity = 1
                self._show_message(self._translate("missing_product_error"))
                return False
            raw_mass = self.view.mass_input.text.strip()
            try:
                mass = parse_mass_kg(raw_mass, tonnes=self.mass_unit == "t")
            except ValueError as exc:
                message = self._translate("invalid_field", name=self._translate("field_mass"))
                self._mark_field_error(self.view.mass_input, message if raw_mass else None)
                raise ValueError(message) from exc

            temp_start = self._parse_required_field(
                self.view.temp_start_input,
                "field_temp_start",
            )
            temp_end = self._parse_required_field(
                self.view.temp_end_input,
                "field_temp_end",
            )
            warnings = [
                warning
                for warning in (
                    self.validate_temperature(
                        self.view.temp_start_input,
                        self._translate("field_temp_start"),
                        temp_start,
                    ),
                    self.validate_temperature(
                        self.view.temp_end_input,
                        self._translate("field_temp_end"),
                        temp_end,
                    ),
                )
                if warning
            ]
            if warnings:
                self._show_message(warnings[0])

            time_h = self._parse_required_field(
                self.view.time_input,
                "field_time",
            )
            if time_h <= 0:
                message = self._translate(
                    "invalid_field",
                    name=self._translate("field_time"),
                )
                self._mark_field_error(self.view.time_input, message)
                raise ValueError(message)

            inputs = FreezingInputs(
                masa_kg=mass,
                T_pocz_C=temp_start,
                T_konc_C=temp_end,
                czas_h=time_h,
            )
            results = calculate_freezing(inputs, product)
            if not self._ensure_product_access(
                self.selected_category,
                self.selected_product,
                lambda: cast(_FreezingResultsPresenter, self).render_results(results),
            ):
                self.clear_results()
                return False
            self.last_results = results
            self._note_successful_job_calculation()
            self._announce_result(self.view.total_label.text)
            self._log_event(
                "calculation_finished",
                {
                    "calculator": "freezing",
                    "mass_unit": self.mass_unit,
                    "custom_product": self._is_custom_product(
                        product.kategoria,
                        product.nazwa,
                    ),
                },
            )
            return True
        except MissingThermalDataError as exc:
            self._show_message(
                self._translate("missing_thermal_data", parameters=", ".join(exc.fields))
            )
            return False
        except ValueError as exc:
            self.clear_results()
            self._show_message(str(exc))
            return False
        except Exception as exc:  # pragma: no cover - UI safety net
            self.clear_results()
            self._record_exception(exc, "calculate_freezing")
            log.exception("Freezing calculation failed")
            self._show_message(self._translate("calc_error", error=exc))
            return False
