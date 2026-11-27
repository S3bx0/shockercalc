"""Coordinate saved cooling jobs and the calculator's in-memory B draft."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Literal, Protocol

from tpof.mobile.offline_jobs import CoolingJob, CoolingJobError, CoolingJobStore, CoolingSnapshot
from tpof.mobile.tabs.freezing import FreezingTabController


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
    ) -> None:
        self._store = store
        self._view = view
        self._calculator = calculator
        self._translate = translate
        self._show_message = show_message
        self._export = export
        self._draft_job_id: str | None = None

    def open_jobs(self) -> None:
        """Open the local index, or cancel B and return to its job."""
        try:
            if self._draft_job_id is not None:
                job_id = self._draft_job_id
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
            if self._draft_job_id is None:
                self._view.open_new(snapshot, on_save=lambda title: self._create_job(title, snapshot))
                return
            job = self._store.save_b(self._draft_job_id, snapshot)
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
        if self._draft_job_id is not None:
            return
        seed = job.variant_a if source_variant == "A" else job.variant_b
        if seed is None:
            return
        self._calculator.begin_job_variant(job.title, seed, source_variant=source_variant)
        self._draft_job_id = job.id

    def _end_draft(self) -> None:
        self._calculator.end_job_variant()
        self._draft_job_id = None
