"""Local cooling jobs with immutable snapshots of completed calculations."""

from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass, fields, replace
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any, Literal
from uuid import UUID, uuid4

from tpof import __version__
from tpof.core import FreezingInputs, FreezingResults, Product
from tpof.mobile.user_data import app_data_dir

SCHEMA_VERSION = 1
COOLING_MODEL_REVISION = "freezing-v1"
ProductSource = Literal["catalog", "custom"]
MassUnit = Literal["kg", "t"]


class CoolingJobError(Exception):
    """A local cooling job could not be saved or loaded."""


class CoolingJobValidationError(CoolingJobError, ValueError):
    """A proposed job or snapshot contains unsupported values."""


class CoolingJobNotFoundError(CoolingJobError, FileNotFoundError):
    """A requested cooling job does not exist."""


def _canonical_id(value: str) -> str:
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("Invalid cooling job identifier")
    return value


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise CoolingJobValidationError("Expected a timestamp with a time zone")
    return value.astimezone(timezone.utc)


def _finite(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _validate_results(results: FreezingResults) -> None:
    inputs = results.inputs
    if (
        not all(_finite(getattr(inputs, field.name)) for field in fields(FreezingInputs))
        or inputs.masa_kg <= 0
        or inputs.czas_h <= 0
        or inputs.T_konc_C >= inputs.T_pocz_C
    ):
        raise CoolingJobValidationError("Invalid cooling inputs")

    product = results.produkt
    if (
        not isinstance(product.nazwa, str) or not product.nazwa.strip()
        or not isinstance(product.kategoria, str) or not product.kategoria.strip()
    ):
        raise CoolingJobValidationError("Invalid product identity")
    for field in fields(Product):
        if field.name in ("nazwa", "kategoria"):
            continue
        value = getattr(product, field.name)
        if value is not None and not _finite(value):
            raise CoolingJobValidationError("Invalid product property")

    if not _finite(results.T_zam_uzyte_C) or type(results.T_zam_szacunkowy) is not bool:
        raise CoolingJobValidationError("Invalid freezing point")
    for field in fields(FreezingResults):
        if field.name.startswith(("Q_", "P_")):
            value = getattr(results, field.name)
            if not _finite(value) or value < 0:
                raise CoolingJobValidationError("Invalid stage result")
    if not _finite(results.Q_total_kJ) or not _finite(results.P_total_kW):
        raise CoolingJobValidationError("Invalid total result")


@dataclass(frozen=True)
class CoolingSnapshot:
    id: str
    calculated_at: datetime
    source: ProductSource
    mass_unit: MassUnit
    model_revision: str
    app_version: str
    results: FreezingResults

    def __post_init__(self) -> None:
        _canonical_id(self.id)
        object.__setattr__(self, "calculated_at", _utc(self.calculated_at))
        if self.source not in ("catalog", "custom") or self.mass_unit not in ("kg", "t"):
            raise CoolingJobValidationError("Invalid source or unit")
        if any(not isinstance(value, str) or not value.strip()
               for value in (self.model_revision, self.app_version)):
            raise CoolingJobValidationError("Missing calculation version")
        _validate_results(self.results)

    @property
    def inputs(self) -> FreezingInputs:
        return self.results.inputs

    @property
    def product(self) -> Product:
        return self.results.produkt

    @classmethod
    def from_results(
        cls,
        results: FreezingResults,
        *,
        source: ProductSource,
        mass_unit: MassUnit = "kg",
        calculated_at: datetime | None = None,
    ) -> CoolingSnapshot:
        return cls(
            id=str(uuid4()),
            calculated_at=datetime.now(timezone.utc) if calculated_at is None else calculated_at,
            source=source,
            mass_unit=mass_unit,
            model_revision=COOLING_MODEL_REVISION,
            app_version=__version__,
            results=replace(results, produkt=replace(results.produkt), inputs=replace(results.inputs)),
        )


@dataclass(frozen=True)
class CoolingJob:
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    variant_a: CoolingSnapshot
    variant_b: CoolingSnapshot | None = None

    def __post_init__(self) -> None:
        _canonical_id(self.id)
        if not isinstance(self.title, str) or not self.title.strip():
            raise CoolingJobValidationError("The job needs a title")
        object.__setattr__(self, "title", self.title.strip())
        object.__setattr__(self, "created_at", _utc(self.created_at))
        object.__setattr__(self, "updated_at", _utc(self.updated_at))
        if self.updated_at < self.created_at:
            raise CoolingJobValidationError("The job update predates its creation")
        if not isinstance(self.variant_a, CoolingSnapshot) or (
            self.variant_b is not None and not isinstance(self.variant_b, CoolingSnapshot)
        ):
            raise CoolingJobValidationError("Invalid job variant")


@dataclass(frozen=True)
class CoolingJobIndex:
    jobs: tuple[CoolingJob, ...]
    unreadable_ids: tuple[str, ...]


def _record(value: object, model: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or value.keys() != {field.name for field in fields(model)}:
        raise ValueError("Unexpected record fields")
    return value


def _decode_snapshot(value: object) -> CoolingSnapshot:
    snapshot = _record(value, CoolingSnapshot)
    result = _record(snapshot["results"], FreezingResults)
    result["produkt"] = Product(**_record(result["produkt"], Product))
    result["inputs"] = FreezingInputs(**_record(result["inputs"], FreezingInputs))
    snapshot["results"] = FreezingResults(**result)
    snapshot["calculated_at"] = datetime.fromisoformat(snapshot["calculated_at"])
    return CoolingSnapshot(**snapshot)


def _decode_job(value: object) -> CoolingJob:
    if not isinstance(value, dict) or type(value.get("schema_version")) is not int:
        raise ValueError("Missing cooling job schema")
    if value.pop("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported cooling job schema")
    job = _record(value, CoolingJob)
    job["created_at"] = datetime.fromisoformat(job["created_at"])
    job["updated_at"] = datetime.fromisoformat(job["updated_at"])
    job["variant_a"] = _decode_snapshot(job["variant_a"])
    if job["variant_b"] is not None:
        job["variant_b"] = _decode_snapshot(job["variant_b"])
    return CoolingJob(**job)


def _encode_job(job: CoolingJob) -> dict[str, Any]:
    payload = asdict(job)
    payload["schema_version"] = SCHEMA_VERSION
    payload["created_at"] = job.created_at.isoformat()
    payload["updated_at"] = job.updated_at.isoformat()
    payload["variant_a"]["calculated_at"] = job.variant_a.calculated_at.isoformat()
    if job.variant_b is not None:
        payload["variant_b"]["calculated_at"] = job.variant_b.calculated_at.isoformat()
    return payload


class CoolingJobStore:
    """Store each cooling job in its own atomically replaced JSON file."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else app_data_dir() / "cooling_jobs"
        self._writer = Lock()

    def create(self, title: str, snapshot: CoolingSnapshot) -> CoolingJob:
        now = datetime.now(timezone.utc)
        job = CoolingJob(str(uuid4()), title, now, now, snapshot)
        self._write(job)
        return job

    def list_jobs(self) -> list[CoolingJob]:
        return list(self.scan_jobs().jobs)

    def scan_jobs(self) -> CoolingJobIndex:
        try:
            paths = list(self.path.iterdir())
        except FileNotFoundError:
            return CoolingJobIndex((), ())
        except OSError as exc:
            raise CoolingJobError("Could not list cooling jobs") from exc

        jobs = []
        unreadable_ids = []
        for path in paths:
            if path.suffix != ".json":
                continue
            try:
                jobs.append(self.load(path.stem))
            except CoolingJobNotFoundError:
                continue  # The file disappeared after the directory was read.
            except CoolingJobError:
                unreadable_ids.append(path.stem)
        jobs.sort(key=lambda job: (job.updated_at, job.id), reverse=True)
        return CoolingJobIndex(tuple(jobs), tuple(sorted(unreadable_ids)))

    def load(self, job_id: str) -> CoolingJob:
        try:
            path = self.path / f"{_canonical_id(job_id)}.json"
        except ValueError as exc:
            raise CoolingJobValidationError("Invalid cooling job identifier") from exc
        try:
            job = _decode_job(json.loads(path.read_text(encoding="utf-8")))
            if job.id != job_id:
                raise ValueError("The cooling job identifier does not match its file")
        except FileNotFoundError as exc:
            raise CoolingJobNotFoundError("Cooling job does not exist") from exc
        except (OSError, TypeError, ValueError, OverflowError, RecursionError) as exc:
            raise CoolingJobError("Could not read cooling job") from exc
        return job

    def save_b(self, job_id: str, snapshot: CoolingSnapshot) -> CoolingJob:
        if not isinstance(snapshot, CoolingSnapshot):
            raise CoolingJobValidationError("Variant B requires a completed calculation")
        with self._writer:
            job = self.load(job_id)
            now = max(job.updated_at, datetime.now(timezone.utc))
            saved = replace(job, updated_at=now, variant_b=snapshot)
            self._write(saved)
            return saved

    def _write(self, job: CoolingJob) -> None:
        path = self.path / f"{job.id}.json"
        temporary = self.path / f".{job.id}.{uuid4()}.tmp"
        try:
            self.path.mkdir(parents=True, exist_ok=True)
            with temporary.open("x", encoding="utf-8") as stream:
                json.dump(_encode_job(job), stream, ensure_ascii=False, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(path)
        except (OSError, ValueError) as exc:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise CoolingJobError("Could not save cooling job") from exc
