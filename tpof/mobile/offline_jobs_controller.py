"""Coordinate saved cooling jobs and the calculator's unfinished variant B."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Literal, NamedTuple, Protocol

from tpof.mobile.freezing_draft import FreezingForm, VariantDraft
from tpof.mobile.offline_jobs import CoolingJob, CoolingJobError, CoolingJobStore, CoolingSnapshot
from tpof.mobile.tabs.freezing import FreezingTabController


class _DraftSource(NamedTuple):
    job_id: str
    updated_at: str
    source_variant: Literal["A", "B"]


class _JobsView(Protocol):
    def open_list(
        self, jobs: Sequence[CoolingJob], *, on_open: Callable[[CoolingJob], None],
        unreadable_ids: Sequence[str],
    ) -> None: ...

    def open_new(
        self, snapshot: CoolingSnapshot, *, on_save: Callable[[str], str | None],
    ) -> None: ...

    def open_detail(
        self, job: CoolingJob, *, on_back: Callable[[], None],
        on_clone: Callable[[CoolingJob], None], on_edit_b: Callable[[CoolingJob], None],
        on_export: Callable[[CoolingJob], object],
    ) -> None: ...


class OfflineJobsController:
    def __init__(
        self, *, store: CoolingJobStore, view: _JobsView, calculator: FreezingTabController,
        translate: Callable[[str], str], show_message: Callable[[str], None],
        export: Callable[[CoolingJob], object],
        on_variant_changed: Callable[[], None] | None = None,
    ) -> None:
        self._store = store
        self._view = view
        self._calculator = calculator
        self._translate = translate
        self._show_message = show_message
        self._export = export
        self._on_variant_changed = on_variant_changed
        self._draft_source: _DraftSource | None = None

    def capture_variant(self, form: FreezingForm, *, use_seed: bool) -> VariantDraft | None:
        """Bind edits to the exact job revision opened by the user."""
        if self._draft_source is None:
            return None
        return VariantDraft(*self._draft_source, use_seed=use_seed, form=form)

    def restore_variant(self, draft: VariantDraft) -> bool:
        """Reopen an unchanged job and restore only the unfinished inputs."""
        if self._draft_source is not None or draft.source_variant not in ("A", "B"):
            return False
        try:
            job = self._store.load(draft.job_id)
        except CoolingJobError:
            return False
        if job.id != draft.job_id or job.updated_at.isoformat() != draft.updated_at:
            return False
        seed = job.variant_a if draft.source_variant == "A" else job.variant_b
        if seed is None:
            return False
        if draft.use_seed and (
            draft.form.category != seed.product.kategoria or draft.form.product != seed.product.nazwa
        ):
            return False
        self._begin_draft(job, source_variant=draft.source_variant)
        self._calculator.restore_variant_fields(draft.form, use_seed=draft.use_seed)
        return True

    def open_jobs(self) -> None:
        """Open the local index, or cancel B and return to its job."""
        try:
            if self._draft_source is not None:
                job_id = self._draft_source.job_id
                self._end_draft()
                self._show_detail(self._store.load(job_id))
                return
            index = self._store.scan_jobs()
        except CoolingJobError:
            self._show_message(self._translate("job_load_failed"))
            return
        self._view.open_list(index.jobs, on_open=self._show_detail, unreadable_ids=index.unreadable_ids)

    def save_calculation(self) -> None:
        """Persist only an authorized result, leaving a failed save available for retry."""
        try:
            snapshot = self._calculator.snapshot_for_job()
            if snapshot is None:
                self._show_message(self._translate("job_calculate_first"))
                return
            if self._draft_source is None:
                self._view.open_new(snapshot, on_save=lambda title: self._create_job(title, snapshot))
                return
            job = self._store.save_b(self._draft_source.job_id, snapshot)
        except CoolingJobError:
            self._show_message(self._translate("job_save_failed"))
            return
        self._end_draft()
        self._show_detail(job)

    def _create_job(self, title: str, snapshot: CoolingSnapshot) -> str | None:
        if not title.strip():
            return self._translate("job_title_required")
        try:
            job = self._store.create(title, snapshot)
        except CoolingJobError:
            return self._translate("job_save_failed")
        self._show_detail(job)
        return None

    def _show_detail(self, job: CoolingJob) -> None:
        self._view.open_detail(
            job,
            on_back=self.open_jobs,
            on_clone=lambda selected: self._begin_draft(selected, source_variant="A"),
            on_edit_b=lambda selected: self._begin_draft(selected, source_variant="B"),
            on_export=self._export,
        )

    def _begin_draft(self, job: CoolingJob, *, source_variant: Literal["A", "B"]) -> None:
        if self._draft_source is not None:
            return
        seed = job.variant_a if source_variant == "A" else job.variant_b
        if seed is None:
            return
        self._calculator.begin_job_variant(job.title, seed, source_variant=source_variant)
        self._draft_source = _DraftSource(job.id, job.updated_at.isoformat(), source_variant)
        if self._on_variant_changed is not None:
            self._on_variant_changed()

    def _end_draft(self) -> None:
        self._calculator.end_job_variant()
        self._draft_source = None
        if self._on_variant_changed is not None:
            self._on_variant_changed()
