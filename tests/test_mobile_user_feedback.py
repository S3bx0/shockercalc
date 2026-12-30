from __future__ import annotations

from tpof.mobile.i18n import translate
from tpof.mobile.services.user_feedback import (
    CONTACT_EMAIL,
    GOOGLE_PLAY_PACKAGE_NAME,
    UserFeedbackController,
    build_feedback_draft,
)


def test_feedback_draft_is_short_and_includes_build_and_optional_details():
    draft = build_feedback_draft(
        translate=lambda key, **kwargs: translate("pl", key, **kwargs),
        language="pl",
        app_version="1.5.18 (126)",
    )

    assert draft.recipient == CONTACT_EMAIL
    assert "1.5.18 (126)" in draft.subject
    assert "Refrigeration Calc 1.5.18 (126)" in draft.body
    assert "język pl" in draft.body
    assert len(draft.body) < 500
    for prompt in ("A/B", "offline", "PDF", "tokeny", "opcjonalnie", "danych klientów"):
        assert prompt in draft.body
    assert "Co się stało?" in draft.body
    assert "Jaki był oczekiwany wynik?" in draft.body
    assert "android id" not in draft.body.casefold()
    assert "numer seryjny" not in draft.body.casefold()


def test_feedback_draft_is_localized_to_english():
    draft = build_feedback_draft(
        translate=lambda key, **kwargs: translate("en", key, **kwargs),
        language="en",
        app_version="1.5.18 (127)",
    )

    assert "1.5.18 (127)" in draft.subject
    assert "Refrigeration Calc 1.5.18 (127)" in draft.body
    assert "language en" in draft.body
    assert len(draft.body) < 500
    for prompt in ("A/B", "offline", "PDF", "tokens", "optional", "customer data"):
        assert prompt in draft.body
    assert "What happened?" in draft.body
    assert "What did you expect?" in draft.body


def test_feedback_controller_opens_native_draft_and_logs_action():
    opened: list[tuple[str, str, str]] = []
    events: list[tuple[str, object]] = []
    messages: list[str] = []
    errors: list[tuple[BaseException, str]] = []
    controller = UserFeedbackController(
        translate=lambda key, **kwargs: translate("pl", key, **kwargs),
        get_language=lambda: "pl",
        open_email=lambda recipient, subject, body: (
            opened.append((recipient, subject, body)) or True
        ),
        open_google_play=lambda _package_name: True,
        show_message=messages.append,
        log_event=lambda name, params=None: events.append((name, params)),
        record_exception=lambda exc, context: errors.append((exc, context)),
        app_version="1.5.18 (126)",
    )

    assert controller.open() is True
    assert opened[0][0] == CONTACT_EMAIL
    assert "1.5.18 (126)" in opened[0][1]
    assert "1.5.18 (126)" in opened[0][2]
    assert events == [
        ("feedback_requested", {"channel": "email", "template_version": 3})
    ]
    assert messages == []
    assert errors == []


def test_feedback_controller_reports_missing_email_app():
    messages: list[str] = []
    controller = UserFeedbackController(
        translate=lambda key, **kwargs: translate("en", key, **kwargs),
        get_language=lambda: "en",
        open_email=lambda _recipient, _subject, _body: False,
        open_google_play=lambda _package_name: False,
        show_message=messages.append,
        log_event=lambda _name, _params=None: None,
        record_exception=lambda _exc, _context: None,
    )

    assert controller.open() is False
    assert messages == [
        "The email app could not be opened. Contact "
        "milczarek.sebastian1988@gmail.com"
    ]


def test_feedback_controller_contains_platform_exception():
    errors: list[tuple[BaseException, str]] = []
    messages: list[str] = []

    def fail(_recipient: str, _subject: str, _body: str) -> bool:
        raise RuntimeError("platform")

    controller = UserFeedbackController(
        translate=lambda key, **kwargs: translate("pl", key, **kwargs),
        get_language=lambda: "pl",
        open_email=fail,
        open_google_play=lambda _package_name: False,
        show_message=messages.append,
        log_event=lambda _name, _params=None: None,
        record_exception=lambda exc, context: errors.append((exc, context)),
    )

    assert controller.open() is False
    assert errors[0][1] == "open_feedback"
    assert "Nie udało się otworzyć aplikacji pocztowej" in messages[0]


def test_feedback_controller_opens_google_play_without_sending_feedback():
    opened: list[str] = []
    events: list[tuple[str, object]] = []
    controller = UserFeedbackController(
        translate=lambda key, **kwargs: translate("pl", key, **kwargs),
        get_language=lambda: "pl",
        open_email=lambda _recipient, _subject, _body: False,
        open_google_play=lambda package_name: opened.append(package_name) or True,
        show_message=lambda _message: None,
        log_event=lambda name, params=None: events.append((name, params)),
        record_exception=lambda _exc, _context: None,
    )

    assert controller.open_google_play_feedback() is True
    assert opened == [GOOGLE_PLAY_PACKAGE_NAME]
    assert events == [("feedback_requested", {"channel": "google_play"})]
