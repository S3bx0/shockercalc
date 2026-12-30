"""Settings dialog controller isolated from the mobile application shell."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from tpof import __version__
from tpof.mobile.constants import BRAND_ICE
from tpof.mobile.currency import (
    SUPPORTED_DISPLAY_CURRENCIES,
    ExchangeRates,
    format_exchange_rate,
)

log = logging.getLogger(__name__)


def _settings_size(
    width: float, height: float, title_height: float, density: float
) -> tuple[float, float]:
    """Return the dialog width and the height available for scrolling."""
    margin = 24 * density
    # KivyMD 1.2 adds outer padding, a gap above custom content and the button row.
    fixed_height = title_height + (32 + 24 + 52) * density
    scroll = min(560 * density, height * 0.68, height - fixed_height - margin)
    return max(1, min(560 * density, width - margin)), max(1, scroll)


class SettingsDialogController:
    """Owns settings-dialog widgets and delegates state changes to the app."""

    def __init__(
        self,
        *,
        translate: Callable[..., str],
        style_button: Callable[[Any, str], None],
        card_bg: Callable[[], Any],
        get_display_currency: Callable[[], str],
        get_exchange_rates: Callable[[], ExchangeRates],
        get_language: Callable[[], str],
        get_auto_update: Callable[[], bool],
        get_status_text: Callable[[], str],
        on_set_unit_system: Callable[[str], None],
        on_set_display_currency: Callable[[str], None],
        on_toggle_auto_update: Callable[[], None],
        on_open_feedback: Callable[[], object],
        on_open_google_play_feedback: Callable[[], object],
        on_open_legal: Callable[[], None],
        app_version: str = __version__,
    ) -> None:
        self._app_version = app_version
        self._translate = translate
        self._style_button = style_button
        self._card_bg = card_bg
        self._get_display_currency = get_display_currency
        self._get_exchange_rates = get_exchange_rates
        self._get_language = get_language
        self._get_auto_update = get_auto_update
        self._get_status_text = get_status_text
        self._on_set_unit_system = on_set_unit_system
        self._on_set_display_currency = on_set_display_currency
        self._on_toggle_auto_update = on_toggle_auto_update
        self._on_open_feedback = on_open_feedback
        self._on_open_google_play_feedback = on_open_google_play_feedback
        self._on_open_legal = on_open_legal

        self._dialog: Any | None = None
        self._currency_buttons: dict[str, Any] = {}
        self._currency_rate_labels: dict[str, Any] = {}
        self._currency_auto_button: Any | None = None
        self._currency_status: Any | None = None

    @property
    def is_open(self) -> bool:
        return self._dialog is not None

    def close(self, *_args) -> None:
        if self._dialog is not None:
            self._dialog.dismiss()
        self._dialog = None
        self._currency_buttons = {}
        self._currency_rate_labels = {}
        self._currency_auto_button = None
        self._currency_status = None

    def refresh(self) -> None:
        """Refreshes the current dialog from application-owned settings state."""

        selected = self._get_display_currency()
        for code, button in self._currency_buttons.items():
            self._style_button(button, "ice" if code == selected else "muted")

        rates = self._get_exchange_rates()
        language = self._get_language()
        for code, label in self._currency_rate_labels.items():
            label.text = format_exchange_rate(code, rates, language) or self._translate(
                "settings_currency_rate_missing", currency=code
            )

        auto_update = self._get_auto_update()
        if self._currency_auto_button is not None:
            self._currency_auto_button.text = self._translate(
                "settings_currency_auto_on" if auto_update else "settings_currency_auto_off"
            )
            self._style_button(
                self._currency_auto_button,
                "ice" if auto_update else "muted",
            )
        if self._currency_status is not None:
            self._currency_status.text = self._get_status_text()

    def open(self) -> bool:
        """Builds and opens the dialog. Kivy imports stay lazy for unit tests."""

        self.close()
        try:
            from kivy.clock import Clock
            from kivy.core.window import Window
            from kivy.metrics import dp
            from kivymd.uix.boxlayout import MDBoxLayout
            from kivymd.uix.button import MDFlatButton, MDRaisedButton
            from kivymd.uix.card import MDCard
            from kivymd.uix.dialog import MDDialog
            from kivymd.uix.label import MDLabel
            from kivymd.uix.scrollview import MDScrollView

            content = MDBoxLayout(
                orientation="vertical",
                spacing=dp(10),
                size_hint_y=None,
            )
            content.bind(minimum_height=content.setter("height"))
            content.add_widget(
                MDLabel(
                    text=self._translate("settings_intro", version=self._app_version),
                    theme_text_color="Primary",
                    font_style="Body2",
                    adaptive_height=True,
                )
            )
            content.add_widget(
                MDLabel(
                    text=self._translate("settings_feedback_title"),
                    theme_text_color="Custom",
                    text_color=BRAND_ICE,
                    font_style="Subtitle1",
                    adaptive_height=True,
                )
            )
            content.add_widget(
                MDLabel(
                    text=self._translate("settings_feedback_hint"),
                    theme_text_color="Hint",
                    font_style="Caption",
                    adaptive_height=True,
                )
            )
            feedback_button = MDRaisedButton(
                text=self._translate("settings_feedback_button"),
                size_hint=(1, None),
                height=dp(48),
                on_release=lambda *_: self._on_open_feedback(),
            )
            self._style_button(feedback_button, "ice")
            content.add_widget(feedback_button)
            content.add_widget(
                MDLabel(
                    text=self._translate("settings_feedback_google_play_hint"),
                    theme_text_color="Hint",
                    font_style="Caption",
                    adaptive_height=True,
                )
            )
            google_play_feedback_button = MDRaisedButton(
                text=self._translate("settings_feedback_google_play_button"),
                size_hint=(1, None),
                height=dp(48),
                on_release=lambda *_: self._on_open_google_play_feedback(),
            )
            self._style_button(google_play_feedback_button, "muted")
            content.add_widget(google_play_feedback_button)
            content.add_widget(
                MDLabel(
                    text=self._translate("settings_currency_title"),
                    theme_text_color="Custom",
                    text_color=BRAND_ICE,
                    font_style="Subtitle1",
                    adaptive_height=True,
                )
            )
            content.add_widget(
                MDLabel(
                    text=self._translate("settings_currency_hint"),
                    theme_text_color="Hint",
                    font_style="Caption",
                    adaptive_height=True,
                )
            )

            currency_row = MDBoxLayout(
                orientation="horizontal",
                spacing=dp(8),
                size_hint_y=None,
                height=dp(48),
            )
            for code in SUPPORTED_DISPLAY_CURRENCIES:
                button = MDRaisedButton(
                    text=code,
                    size_hint_x=1,
                    on_release=lambda _button, selected=code: (
                        self._on_set_display_currency(selected)
                    ),
                )
                self._currency_buttons[code] = button
                currency_row.add_widget(button)
            content.add_widget(currency_row)

            rates_card = MDCard(
                orientation="vertical",
                padding=[dp(12), dp(10), dp(12), dp(10)],
                spacing=dp(6),
                size_hint_y=None,
                height=dp(270),
                radius=[dp(14), dp(14), dp(14), dp(14)],
                elevation=2,
                md_bg_color=self._card_bg(),
            )
            rates_card.add_widget(
                MDLabel(
                    text=self._translate("settings_currency_rates_title"),
                    theme_text_color="Custom",
                    text_color=BRAND_ICE,
                    font_style="Subtitle2",
                    size_hint_y=None,
                    height=dp(28),
                )
            )
            for code in SUPPORTED_DISPLAY_CURRENCIES:
                rate_label = MDLabel(
                    text="",
                    theme_text_color="Primary",
                    font_style="Body2",
                    halign="center",
                    valign="middle",
                    size_hint_y=None,
                    height=dp(32),
                )
                rate_label.bind(
                    size=lambda widget, size: setattr(widget, "text_size", size)
                )
                self._currency_rate_labels[code] = rate_label
                rates_card.add_widget(rate_label)

            auto_row = MDBoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(48),
            )
            self._currency_auto_button = MDRaisedButton(
                text="",
                size_hint_x=1,
                on_release=lambda *_: self._on_toggle_auto_update(),
            )
            auto_row.add_widget(self._currency_auto_button)
            rates_card.add_widget(auto_row)
            self._currency_status = MDLabel(
                text="",
                theme_text_color="Hint",
                font_style="Caption",
                halign="center",
                valign="middle",
                size_hint_y=None,
                height=dp(54),
            )
            self._currency_status.bind(
                size=lambda widget, size: setattr(widget, "text_size", size)
            )
            rates_card.add_widget(self._currency_status)
            content.add_widget(rates_card)
            content.add_widget(
                MDLabel(
                    text=self._translate("units_title"),
                    theme_text_color="Custom",
                    text_color=BRAND_ICE,
                    font_style="Subtitle1",
                    adaptive_height=True,
                )
            )
            content.add_widget(
                MDLabel(
                    text=self._translate("units_metric_active"),
                    theme_text_color="Custom",
                    text_color=(0.85, 0.98, 1.0, 1),
                    font_style="Body2",
                    adaptive_height=True,
                )
            )
            content.add_widget(
                MDLabel(
                    text=self._translate("units_imperial_disabled"),
                    theme_text_color="Hint",
                    font_style="Caption",
                    adaptive_height=True,
                )
            )

            metric_row = MDBoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(48),
            )
            metric_button = MDRaisedButton(
                text=self._translate("units_metric"),
                size_hint_x=1,
                on_release=lambda *_: self._on_set_unit_system("metric"),
            )
            self._style_button(metric_button, "ice")
            metric_row.add_widget(metric_button)
            content.add_widget(metric_row)

            imperial_row = MDBoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(48),
            )
            imperial_row.add_widget(
                MDFlatButton(
                    text=self._translate("units_imperial"),
                    size_hint_x=1,
                    disabled=True,
                )
            )
            content.add_widget(imperial_row)
            content.add_widget(
                MDLabel(
                    text=self._translate("settings_legal_title"),
                    theme_text_color="Custom",
                    text_color=BRAND_ICE,
                    font_style="Subtitle1",
                    adaptive_height=True,
                )
            )
            content.add_widget(
                MDLabel(
                    text=self._translate("settings_legal_hint"),
                    theme_text_color="Hint",
                    font_style="Caption",
                    adaptive_height=True,
                )
            )
            legal_button = MDRaisedButton(
                text=self._translate("settings_legal_button"),
                size_hint=(1, None),
                height=dp(48),
                on_release=lambda *_: self._on_open_legal(),
            )
            self._style_button(legal_button, "muted")
            content.add_widget(legal_button)

            settings_scroll = MDScrollView(
                size_hint=(1, None),
                do_scroll_x=False,
            )
            settings_scroll.add_widget(content)
            self.refresh()
            dialog = MDDialog(
                title=self._translate("settings_title"),
                type="custom",
                content_cls=settings_scroll,
                buttons=[
                    MDFlatButton(
                        text=self._translate("close"),
                        size_hint_y=None,
                        _min_height=dp(48),
                        on_release=self.close,
                    ),
                ],
            )

            def resize(*_args: object) -> None:
                dialog.width, settings_scroll.height = _settings_size(
                    Window.width, Window.height, dialog.ids.title.height, dp(1)
                )
                dialog.update_height()

            # KivyMD otherwise uses the previous dialog height as a minimum width.
            Window.unbind(on_resize=dialog.update_width)
            after_resize = Clock.create_trigger(resize, 0)

            def dismiss(*_args: object) -> None:
                Window.unbind(size=after_resize, on_resize=after_resize)
                dialog.ids.title.unbind(height=after_resize)
                after_resize.cancel()

            dialog.bind(on_dismiss=dismiss)
            dialog.ids.container.bind(height=dialog.setter("height"))
            dialog.ids.title.bind(height=after_resize)
            Window.bind(size=after_resize, on_resize=after_resize)
            resize()
            self._dialog = dialog
            dialog.open()
            return True
        except Exception:
            log.exception("Ustawienia aplikacji")
            self.close()
            return False
