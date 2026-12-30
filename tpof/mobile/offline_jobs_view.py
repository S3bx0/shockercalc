"""Kivy dialogs for locally saved cooling jobs and their comparison."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any

from tpof.mobile.offline_job_comparison import (
    build_cooling_comparison,
    format_cooling_mass,
    format_cooling_value,
)
from tpof.mobile.theme import style_app_button

if TYPE_CHECKING:
    from tpof.mobile.offline_job_comparison import CoolingComparisonRow
    from tpof.mobile.offline_jobs import CoolingJob, CoolingSnapshot


_LABELS = {
    "pl": {
        "jobs": "Zlecenia",
        "empty": "Nie ma zapisanych zleceń. Po obliczeniu wybierz „Zapisz do zlecenia”.",
        "unreadable": "Nie udało się odczytać części zapisanych zleceń.",
        "open": "Otwórz zlecenie",
        "close": "Zamknij",
        "create": "Nowe zlecenie",
        "title": "Nazwa zlecenia",
        "cancel": "Anuluj",
        "save": "Zapisz wariant A",
        "job": "Zlecenie",
        "a_only": "Zapisany tylko wariant A",
        "a_and_b": "Zapisane warianty A i B",
        "compare": "Porównanie wyników",
        "summary_a": "Wyniki wariantu A",
        "clone": "Utwórz B z A",
        "edit_b": "Edytuj zapisany B",
        "clone_again": "Przelicz B z A",
        "replace_b": "Zapis zastąpi dotychczasowy wariant B. Wariant A pozostanie bez zmian.",
        "export_a": "PDF wariantu A",
        "export": "Wspólny PDF A i B",
        "back": "Wróć do zleceń",
        "inputs": "Dane wejściowe",
        "stages": "Wyniki etapów",
        "energy": "energia",
        "power": "moc",
        "changed": "Zmieniono",
        "product": "Produkt",
        "source": "Źródło produktu",
        "catalog": "Katalog",
        "custom": "Produkt własny",
        "mass": "Masa",
        "start_temperature": "Temperatura początkowa",
        "end_temperature": "Temperatura końcowa",
        "time": "Czas procesu",
        "freezing_point": "Użyty punkt zamarzania",
        "estimated": "szacunkowo",
    },
    "en": {
        "jobs": "Jobs",
        "empty": "No saved jobs. After calculating, choose Save to job.",
        "unreadable": "Some saved jobs could not be read.",
        "open": "Open job",
        "close": "Close",
        "create": "New job",
        "title": "Job name",
        "cancel": "Cancel",
        "save": "Save variant A",
        "job": "Job",
        "a_only": "Only variant A saved",
        "a_and_b": "Variants A and B saved",
        "compare": "Compare results",
        "summary_a": "Variant A results",
        "clone": "Create B from A",
        "edit_b": "Edit saved B",
        "clone_again": "Recalculate B from A",
        "replace_b": "Saving will replace variant B. Variant A will stay unchanged.",
        "export_a": "Variant A PDF",
        "export": "Combined PDF for A and B",
        "back": "Back to jobs",
        "inputs": "Inputs",
        "stages": "Stage results",
        "energy": "energy",
        "power": "power",
        "changed": "Changed",
        "product": "Product",
        "source": "Product source",
        "catalog": "Catalogue",
        "custom": "Custom product",
        "mass": "Mass",
        "start_temperature": "Starting temperature",
        "end_temperature": "Final temperature",
        "time": "Process time",
        "freezing_point": "Freezing point used",
        "estimated": "estimated",
    },
}
_TOTALS = {"total_energy", "total_power"}


@dataclass(frozen=True)
class _Input:
    key: str
    a: str
    b: str | None
    changed: bool = False


def _input_rows(a: CoolingSnapshot, b: CoolingSnapshot | None, language: str) -> list[_Input]:
    labels = _LABELS[language]
    rows = [
        _Input(
            "product",
            a.product.nazwa,
            b.product.nazwa if b else None,
            b is not None and a.product != b.product,
        ),
        _Input(
            "source",
            labels[a.source],
            labels[b.source] if b else None,
            b is not None and a.source != b.source,
        ),
        _Input(
            "mass",
            format_cooling_mass(a, language),
            format_cooling_mass(b, language) if b else None,
            b is not None and a.inputs.masa_kg != b.inputs.masa_kg,
        ),
    ]
    input_fields = (
        ("start_temperature", "T_pocz_C", "°C"),
        ("end_temperature", "T_konc_C", "°C"),
        ("time", "czas_h", "h"),
    )
    for key, attribute, unit in input_fields:
        value_a = getattr(a.inputs, attribute)
        value_b = getattr(b.inputs, attribute) if b else None
        rows.append(
            _Input(
                key,
                format_cooling_value(value_a, unit, language=language),
                format_cooling_value(value_b, unit, language=language) if b else None,
                b is not None and value_a != value_b,
            )
        )
    rows.append(
        _Input(
            "freezing_point",
            _format_freezing_point(a, language),
            _format_freezing_point(b, language) if b else None,
            b is not None
            and (a.results.T_zam_uzyte_C, a.results.T_zam_szacunkowy)
            != (b.results.T_zam_uzyte_C, b.results.T_zam_szacunkowy),
        )
    )
    return rows


def _format_freezing_point(snapshot: CoolingSnapshot, language: str) -> str:
    result = snapshot.results
    value = format_cooling_value(result.T_zam_uzyte_C, "°C", language=language)
    if result.T_zam_szacunkowy:
        return f"{value} ({_LABELS[language]['estimated']})"
    return value


class OfflineJobsView:
    """Render saved jobs. Callbacks own storage, calculator navigation and PDF export."""

    def __init__(
        self,
        *,
        get_language: Callable[[], str] = lambda: "pl",
        style_button: Callable[[Any, str], None] | None = None,
    ) -> None:
        self._get_language = get_language
        self._style_button = style_button or style_app_button
        self._dialog: Any | None = None

    @property
    def is_open(self) -> bool:
        return self._dialog is not None

    def close(self) -> bool:
        dialog, self._dialog = self._dialog, None
        if dialog is None:
            return False
        dialog.dismiss()
        return True

    def _language(self) -> str:
        return "en" if self._get_language() == "en" else "pl"

    def open_list(
        self,
        jobs: Sequence[CoolingJob],
        *,
        on_open: Callable[[CoolingJob], None],
        unreadable_ids: Sequence[str] = (),
    ) -> None:
        language = self._language()
        labels = _LABELS[language]
        content = self._column(spacing=12)

        def open_job(job: CoolingJob) -> None:
            self.close()
            on_open(job)

        if unreadable_ids:
            content.add_widget(self._label(labels["unreadable"]))
        if not jobs and not unreadable_ids:
            content.add_widget(self._label(labels["empty"]))
        date_format = "%Y-%m-%d %H:%M" if language == "en" else "%d.%m.%Y %H:%M"
        for job in jobs:
            line = self._column(spacing=4)
            line.add_widget(self._label(job.title, strong=True))
            summary = [job.updated_at.astimezone().strftime(date_format)]
            for letter, variant in (("A", job.variant_a), ("B", job.variant_b)):
                if variant is not None:
                    mass = format_cooling_mass(variant, language)
                    summary.append(f"{letter} · {variant.product.nazwa} · {mass}")
            line.add_widget(self._label("\n".join(summary)))
            line.add_widget(self._button(labels["open"], partial(open_job, job)))
            content.add_widget(line)
        self._open(labels["jobs"], content, labels["close"], self.close)

    def open_new(self, snapshot: CoolingSnapshot, *, on_save: Callable[[str], str | None]) -> None:
        from kivy.metrics import dp, sp
        from kivymd.uix.textfield import MDTextField

        language = self._language()
        labels = _LABELS[language]
        content = self._column()
        content.add_widget(self._label(snapshot.product.nazwa, strong=True))
        power = format_cooling_value(snapshot.results.P_total_kW, "kW", language=language)
        content.add_widget(self._label(f"A · {power}"))

        title = MDTextField(
            hint_text=labels["title"],
            mode="rectangle",
            multiline=False,
            size_hint_y=None,
            height=max(dp(60), sp(32) + dp(22)),
        )
        error_text = self._label("")

        def save() -> None:
            name = title.text.strip()
            if not name or self._dialog is not dialog:
                return
            error = on_save(name)
            if error:
                error_text.text = error
            elif self._dialog is dialog:
                self.close()

        save_button = self._button(labels["save"], save)

        def sync_save(_input: Any, value: str) -> None:
            save_button.disabled = not value.strip()
            error_text.text = ""

        title.bind(text=sync_save, on_text_validate=lambda *_: save())
        sync_save(title, title.text)
        content.add_widget(title)
        content.add_widget(error_text)
        content.add_widget(save_button)
        dialog = self._open(
            labels["create"], content, labels["cancel"], self.close, title_input=title
        )

    def open_detail(
        self,
        job: CoolingJob,
        *,
        on_back: Callable[[], None],
        on_clone: Callable[[CoolingJob], None],
        on_edit_b: Callable[[CoolingJob], None],
        on_export: Callable[[CoolingJob], object],
    ) -> None:
        language = self._language()
        labels = _LABELS[language]
        comparison = build_cooling_comparison(job, language=language)
        has_b = job.variant_b is not None
        content = self._column(spacing=10)
        content.add_widget(self._label(job.title, strong=True))
        content.add_widget(self._label(labels["a_and_b" if has_b else "a_only"]))

        def start_variant(callback: Callable[[CoolingJob], None]) -> None:
            self.close()
            callback(job)

        def back() -> None:
            self.close()
            on_back()

        clone = partial(start_variant, on_clone)
        if has_b:
            content.add_widget(self._label(labels["replace_b"]))
            content.add_widget(self._button(labels["edit_b"], partial(start_variant, on_edit_b)))
            content.add_widget(self._button(labels["clone_again"], clone, "muted"))
        else:
            content.add_widget(self._button(labels["clone"], clone))
        export_label = labels["export" if has_b else "export_a"]
        content.add_widget(self._button(export_label, lambda: on_export(job), "muted"))
        content.add_widget(self._label(labels["compare" if has_b else "summary_a"], strong=True))
        if comparison.process_times_note:
            content.add_widget(self._label(comparison.process_times_note))

        for row in comparison.rows:
            if row.key in _TOTALS:
                content.add_widget(self._result_row(row, language, has_b))

        content.add_widget(self._label(labels["inputs"], strong=True))
        time_delta = next(row.delta for row in comparison.rows if row.key == "time")
        for row_input in _input_rows(job.variant_a, job.variant_b, language):
            title = labels[row_input.key]
            if row_input.changed:
                title = f"{title} · {labels['changed']}"
            delta = None
            if row_input.key == "time" and time_delta is not None:
                delta = format_cooling_value(time_delta, "h", signed=True, language=language)
            content.add_widget(self._paired_row(title, row_input.a, row_input.b, delta))

        content.add_widget(self._label(labels["stages"], strong=True))
        for row in comparison.rows:
            if row.key != "time" and row.key not in _TOTALS:
                content.add_widget(self._result_row(row, language, has_b))
        self._open(labels["job"], content, labels["back"], back)

    def _result_row(self, row: CoolingComparisonRow, language: str, has_b: bool) -> Any:
        title = row.label
        if row.key not in _TOTALS:
            kind = "energy" if row.key.endswith("_energy") else "power"
            title = f"{title} · {_LABELS[language][kind]}"
        value_a = format_cooling_value(row.a, row.unit, language=language)
        if not has_b:
            return self._paired_row(title, value_a, None)
        value_b = format_cooling_value(row.b, row.unit, language=language)
        delta = format_cooling_value(row.delta, row.unit, signed=True, language=language)
        if row.percent is not None:
            percent = format_cooling_value(row.percent, "%", signed=True, language=language)
            delta = f"{delta} ({percent})"
        return self._paired_row(title, value_a, value_b, delta)

    def _paired_row(
        self, title: str, value_a: str, value_b: str | None, delta: str | None = None
    ) -> Any:
        from kivy.metrics import Metrics, dp

        row = self._column(spacing=3)
        row.add_widget(self._label(title, strong=True))
        values = self._column(spacing=3)
        values.add_widget(self._label(f"A · {value_a}"))
        if value_b is not None:
            values.add_widget(self._label(f"B · {value_b}"))
        if delta is not None:
            values.add_widget(self._label(f"Δ (B−A) · {delta}"))

        def resize(_widget: Any, width: float) -> None:
            # Three labelled columns need width; retain full-width rows at large text sizes.
            values.orientation = (
                "horizontal" if width >= dp(420) and Metrics.fontscale < 1.25 else "vertical"
            )

        values.bind(width=resize)
        resize(values, values.width)
        row.add_widget(values)
        return row

    @staticmethod
    def _column(spacing: int = 8) -> Any:
        from kivy.metrics import dp
        from kivymd.uix.boxlayout import MDBoxLayout

        content = MDBoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(spacing))
        content.bind(minimum_height=content.setter("height"))
        return content

    @staticmethod
    def _label(text: str, *, strong: bool = False) -> Any:
        from kivymd.uix.label import MDLabel

        label = MDLabel(
            text=text,
            markup=False,
            font_style="Subtitle2" if strong else "Body2",
            theme_text_color="Primary",
            size_hint_y=None,
        )
        label.bind(width=lambda widget, width: setattr(widget, "text_size", (width, None)))
        label.bind(texture_size=lambda widget, size: setattr(widget, "height", size[1]))
        label.text_size = (label.width, None)
        label.height = label.texture_size[1]
        return label

    def _button(self, text: str, on_press: Callable[[], Any], variant: str = "primary") -> Any:
        from kivy.metrics import dp, sp
        from kivymd.uix.button import MDRaisedButton

        button = MDRaisedButton(
            text=text,
            size_hint=(1, None),
            # KivyMD 1.2 recomputes height from this property during layout.
            _min_height=max(dp(48), sp(24) + dp(20)),
            on_release=lambda *_: on_press(),
        )
        self._style_button(button, variant)
        return button

    def _open(
        self,
        title: str,
        content: Any,
        close_text: str,
        on_close: Callable[[], Any],
        *,
        title_input: Any | None = None,
    ) -> Any:
        from kivy.clock import Clock
        from kivy.core.window import Window
        from kivy.metrics import dp
        from kivy.uix.modalview import ModalView
        from kivymd.uix.card import MDCard
        from kivymd.uix.scrollview import MDScrollView

        self.close()
        content.padding = [0, dp(4), dp(6), dp(6)]
        scroll = MDScrollView(do_scroll_x=False)
        scroll.add_widget(content)

        header = self._label(title, strong=True)
        close_button = self._button(close_text, on_close, "muted")
        card = MDCard(
            orientation="vertical",
            padding=dp(16),
            spacing=dp(10),
            radius=[dp(16)] * 4,
        )
        card.add_widget(header)
        card.add_widget(scroll)
        card.add_widget(close_button)
        dialog = ModalView(
            size_hint=(None, None),
            auto_dismiss=False,
            background="",
            background_color=(0, 0, 0, 0),
        )
        dialog.add_widget(card)

        def resize(*_args: object) -> None:
            # Keep the navigation button visible with keyboard, rotation or large text.
            desired_height = header.height + close_button.height + content.minimum_height + dp(52)
            dialog.width = min(dp(560), Window.width - dp(24))
            dialog.height = min(desired_height, Window.height - dp(24))

        # SDL can publish its logical size before its framebuffer has resized.
        resize_after_window_change = Clock.create_trigger(resize, 0)

        def on_keyboard(_window: Any, key: int, *_args: object) -> bool:
            if key != 27 or self._dialog is not dialog:
                return False
            if title_input is not None and title_input.focus and Window.keyboard_height:
                title_input.focus = False
            else:
                on_close()
            return True

        def dismiss(*_args: object) -> None:
            Window.unbind(
                size=resize_after_window_change,
                on_resize=resize_after_window_change,
                keyboard_height=resize_after_window_change,
                on_keyboard=on_keyboard,
            )
            resize_after_window_change.cancel()
            content.unbind(minimum_height=resize)
            if self._dialog is dialog:
                self._dialog = None

        dialog.bind(on_dismiss=dismiss)
        header.bind(height=resize)
        close_button.bind(height=resize)
        content.bind(minimum_height=resize)
        Window.bind(
            size=resize_after_window_change,
            on_resize=resize_after_window_change,
            keyboard_height=resize_after_window_change,
            on_keyboard=on_keyboard,
        )
        resize()
        self._dialog = dialog
        dialog.open()
        return dialog
