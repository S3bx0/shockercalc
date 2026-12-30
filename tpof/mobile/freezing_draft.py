"""Private, replaceable state of the unfinished mobile cooling form."""

from __future__ import annotations

from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from tpof.mobile import user_data

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class FreezingForm:
    category: str | None
    product: str | None
    mass_unit: str
    fields: tuple[str, str, str, str]


@dataclass(frozen=True)
class VariantDraft:
    job_id: str
    updated_at: str
    source_variant: Literal["A", "B"]
    use_seed: bool
    form: FreezingForm


@dataclass(frozen=True)
class FreezingDraft:
    main: FreezingForm | None
    variant: VariantDraft | None = None


def _decode_form(value: object) -> FreezingForm:
    if not isinstance(value, dict) or value.keys() != {
        "category",
        "product",
        "mass_unit",
        "fields",
    }:
        raise ValueError("Invalid cooling form")
    category, product = value["category"], value["product"]
    for label in (category, product):
        if label is not None and (
            not isinstance(label, str) or not label.strip() or len(label) > 256
        ):
            raise ValueError("Invalid product selection")
    if product is not None and category is None:
        raise ValueError("Missing product category")
    if value["mass_unit"] not in ("kg", "t"):
        raise ValueError("Unsupported mass unit")

    # Keep incomplete input verbatim. Numeric validation belongs to calculation.
    fields = value["fields"]
    if (
        not isinstance(fields, (list, tuple))
        or len(fields) != 4
        or any(not isinstance(text, str) or len(text) > 128 for text in fields)
    ):
        raise ValueError("Invalid cooling inputs")
    return FreezingForm(category, product, value["mass_unit"], tuple(fields))


def _decode_variant(value: object) -> VariantDraft:
    keys = {"job_id", "updated_at", "source_variant", "use_seed", "form"}
    if not isinstance(value, dict) or value.keys() != keys:
        raise ValueError("Invalid variant draft")
    job_id, updated_at = value["job_id"], value["updated_at"]
    if not isinstance(job_id, str) or str(UUID(job_id)) != job_id:
        raise ValueError("Invalid job identifier")
    if not isinstance(updated_at, str) or len(updated_at) > 40:
        raise ValueError("Invalid job timestamp")
    timestamp = datetime.fromisoformat(updated_at)
    if timestamp.tzinfo is None or timestamp.isoformat() != updated_at:
        raise ValueError("Invalid job timestamp")
    if value["source_variant"] not in ("A", "B") or not isinstance(value["use_seed"], bool):
        raise ValueError("Invalid variant source")
    return VariantDraft(
        job_id, updated_at, value["source_variant"], value["use_seed"], _decode_form(value["form"])
    )


def _decode_draft(value: object) -> FreezingDraft:
    if not isinstance(value, dict) or value.keys() != {"schema_version", "main", "variant"}:
        raise ValueError("Invalid cooling draft")
    version = value["schema_version"]
    if type(version) is not int or version != SCHEMA_VERSION:
        raise ValueError("Unsupported cooling draft schema")
    return FreezingDraft(
        _decode_form(value["main"]) if value["main"] is not None else None,
        _decode_variant(value["variant"]) if value["variant"] is not None else None,
    )


class FreezingDraftStore:
    """Keep one draft, independent of completed jobs and calculation results."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else user_data.app_data_dir() / "freezing_draft.json"

    def load(self) -> FreezingDraft | None:
        try:
            return _decode_draft(user_data._read_json(self.path, None))
        except (ValueError, RecursionError):
            return None

    def save(self, draft: FreezingDraft | None) -> None:
        # user_data._write_json can leave this file behind on interrupted writes.
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        if draft is None:
            self.path.unlink(missing_ok=True)
            temporary.unlink(missing_ok=True)
            return
        payload = {"schema_version": SCHEMA_VERSION, **asdict(draft)}
        _decode_draft(payload)
        try:
            user_data._write_json(self.path, payload)
        except (OSError, ValueError):
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise
