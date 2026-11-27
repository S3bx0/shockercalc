"""Mobile PDF export helpers."""
from __future__ import annotations

import logging
import os
import re
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path

from tpof.core.models import FreezingResults
from tpof.mobile.android_bridge import (
    _purge_host_arch_fonttools_so,
    _runtime_font_path,
)
from tpof.mobile.catalog import _safe_image_path
from tpof.mobile.offline_jobs import CoolingJob

log = logging.getLogger(__name__)

_MAX_PRODUCT_FILENAME_CHARS = 48


def _pdf_output_dir() -> Path:
    """Zwraca prywatny katalog PDF bez żądania szerokich uprawnień storage."""
    if "ANDROID_ARGUMENT" in os.environ:
        private_root = Path(os.environ.get("ANDROID_PRIVATE", os.getcwd()))
        pdf_dir = private_root / "pdf"
        try:
            pdf_dir.mkdir(parents=True, exist_ok=True)
            return pdf_dir
        except OSError:
            return private_root
    return Path.cwd()


class PdfExportController:
    """Build, save and share freezing reports without depending on Kivy."""

    def __init__(
        self,
        *,
        get_results: Callable[[], FreezingResults | None],
        translate: Callable[..., str],
        show_message: Callable[[str], None],
        share_file: Callable[[str, str, str, str], bool],
        log_event: Callable[[str, Mapping[str, object] | None], None],
        record_exception: Callable[[BaseException, str], None],
        output_dir: Callable[[], Path] = _pdf_output_dir,
        now: Callable[[], datetime] = datetime.now,
        pdf_builder: Callable[[FreezingResults], bytes | None] | None = None,
    ) -> None:
        self._get_results = get_results
        self._translate = translate
        self._show_message = show_message
        self._share_file = share_file
        self._log_event = log_event
        self._record_exception = record_exception
        self._output_dir = output_dir
        self._now = now
        self._pdf_builder = pdf_builder or self.build_pdf_bytes

    @staticmethod
    def build_pdf_bytes(results: FreezingResults) -> bytes | None:
        """Build a PDF without exposing source product properties."""
        runtime_font = _runtime_font_path()
        if runtime_font is not None:
            try:
                from tpof.core.pdf_report import build_pdf

                img_path = _safe_image_path(results.produkt.nazwa)
                return build_pdf(
                    results,
                    font_path=runtime_font,
                    product_image_path=Path(img_path) if img_path else None,
                    watermark_image_path=None,
                )
            except ImportError:
                pass
        try:
            _purge_host_arch_fonttools_so()
            from tpof.core.pdf_report_mobile import build_pdf_simple
        except ImportError:
            return None
        return build_pdf_simple(results, font_path=runtime_font)

    def export(self) -> Path | None:
        """Export the latest freezing result and return its saved path."""
        results = self._get_results()
        if results is None:
            self._show_message(self._translate("pdf_first"))
            return None
        product_name = re.sub(r"[^\w-]+", "_", results.produkt.nazwa)
        product_name = product_name[:_MAX_PRODUCT_FILENAME_CHARS].strip("_-") or "product"
        return self._export_report(product_name, lambda _now: self._pdf_builder(results))

    def export_job(self, job: CoolingJob, *, language: str) -> Path | None:
        """Export both saved variants together using the existing share path."""

        def build(now: datetime) -> bytes:
            from tpof.mobile.offline_job_report import build_cooling_job_pdf

            return build_cooling_job_pdf(job, language=language, exported_at=now.astimezone())

        return self._export_report(f"Job_{job.id[:8]}", build, is_job=True)

    def _export_report(
        self, name: str, build: Callable[[datetime], bytes | None], *, is_job: bool = False,
    ) -> Path | None:
        try:
            now = self._now()
            pdf_bytes = build(now)
            if pdf_bytes is None:
                self._show_message(self._translate("pdf_unavailable"))
                return None
            out_dir = self._output_dir()
            out_dir.mkdir(parents=True, exist_ok=True)
            timestamp = now.strftime("%Y%m%d_%H%M%S_%f" if is_job else "%Y%m%d_%H%M%S")
            out_path = out_dir / f"RefrigerationCalc_{name}_{timestamp}.pdf"
            out_path.write_bytes(pdf_bytes)
            self._log_event("pdf_generated", {"calculator": "freezing"})
            if self._share_file(
                str(out_path),
                "application/pdf",
                self._translate("job_pdf_share_subject" if is_job else "pdf_share_subject"),
                self._translate("job_pdf_share_text" if is_job else "pdf_share_text"),
            ):
                self._log_event("report_shared", {"calculator": "freezing"})
            else:
                self._show_message(self._translate("saved", path=out_path))
            return out_path
        except Exception as exc:  # pragma: no cover - UI feedback
            self._record_exception(exc, "export_pdf")
            log.exception("Eksport PDF")
            self._show_message(self._translate("pdf_error", error=exc))
            return None
