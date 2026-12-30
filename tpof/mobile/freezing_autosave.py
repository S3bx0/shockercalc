"""Coalesce form edits and resume a single unfinished cooling session."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from tpof.mobile.freezing_draft import FreezingDraft, FreezingDraftStore
from tpof.mobile.offline_jobs_controller import OfflineJobsController
from tpof.mobile.tabs.freezing import FreezingTabController


class _Timer(Protocol):
    def cancel(self) -> None: ...


class FreezingAutosave:
    def __init__(
        self,
        calculator: FreezingTabController,
        jobs: OfflineJobsController,
        store: FreezingDraftStore,
        *,
        schedule_once: Callable[[Callable[[float], None], float], _Timer],
    ) -> None:
        self._calculator = calculator
        self._jobs = jobs
        self._store = store
        self._schedule_once = schedule_once
        self._timer: _Timer | None = None
        self._started = False
        self._saved: FreezingDraft | None = None
        self._failed = False

    def start(self) -> None:
        """Restore once, before listening for edits. Never re-run a calculation."""
        if self._started or self._calculator.view is None:
            return
        draft = self._saved = self._store.load()
        if draft and draft.main:
            self._calculator.restore_form(draft.main)
        if draft and draft.variant and not self._jobs.restore_variant(draft.variant):
            self._calculator.set_form_notice("form_variant_changed")
        self._calculator.on_form_change = self._changed
        self._started = True
        if draft:
            # Drop references to removed catalogue entries or superseded jobs.
            self.flush()

    def _changed(self, immediate: bool) -> None:
        if immediate:
            self.flush()
            return
        if self._timer is not None:
            self._timer.cancel()
        self._timer = self._schedule_once(self.flush, 0.35)

    def flush(self, _dt: float = 0) -> None:
        """Finish a pending save synchronously before Android can suspend the app."""
        if not self._started:
            return
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        calc = self._calculator
        main = calc.pending_main_form()
        variant = self._jobs.capture_variant(calc.current_form(), use_seed=calc.using_saved_product)
        draft = FreezingDraft(main, variant) if main or variant else None
        if draft == self._saved and not self._failed:
            return
        try:
            self._store.save(draft)
        except (OSError, ValueError):
            self._failed = True
            calc.set_form_notice("form_save_failed")
            return
        self._saved = draft
        if self._failed:
            self._failed = False
            calc.set_form_notice(None)
