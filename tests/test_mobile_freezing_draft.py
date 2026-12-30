import json
from dataclasses import replace

import pytest

from tpof.mobile import user_data
from tpof.mobile.freezing_draft import (
    FreezingDraft,
    FreezingDraftStore,
    FreezingForm,
    VariantDraft,
)

MAIN = FreezingForm(None, None, "t", ("01,00", "-", "", "2,"))
VARIANT = VariantDraft(
    job_id="ad942aa5-b6af-4f25-966c-f2439f31d085",
    updated_at="2026-11-27T16:05:12.123456+00:00",
    source_variant="A",
    use_seed=True,
    form=FreezingForm("owoce", "Jabłka", "kg", ("100", "15", "-18", "2.0")),
)


def test_private_draft_keeps_only_the_latest_unfinished_form(tmp_path, monkeypatch):
    monkeypatch.setattr(user_data, "app_data_dir", lambda: tmp_path)
    store = FreezingDraftStore()
    assert store.load() is None

    store.save(FreezingDraft(MAIN))
    assert FreezingDraftStore().load() == FreezingDraft(MAIN)
    updated = FreezingDraft(replace(MAIN, category="owoce"))
    store.save(updated)
    assert FreezingDraftStore().load() == updated
    assert list(tmp_path.iterdir()) == [tmp_path / "freezing_draft.json"]

    # A previous process may have stopped before replacing the draft.
    (tmp_path / "freezing_draft.json.tmp").write_text("interrupted", encoding="utf-8")
    store.save(None)
    store.save(None)
    assert not list(tmp_path.iterdir())
    assert store.load() is None


@pytest.mark.parametrize(
    "draft",
    [
        FreezingDraft(None, VARIANT),
        FreezingDraft(MAIN, replace(VARIANT, source_variant="B", use_seed=False)),
    ],
)
def test_variant_round_trips_independently_of_main_form(tmp_path, draft):
    path = tmp_path / "private" / "draft.json"
    FreezingDraftStore(path).save(draft)
    assert FreezingDraftStore(path).load() == draft


@pytest.mark.parametrize("data", [b'{"main":', b"[]", b"{}", b"\xff", b"[" * 2000])
def test_corrupt_file_does_not_block_startup_or_get_rewritten(tmp_path, data):
    path = tmp_path / "draft.json"
    path.write_bytes(data)
    assert FreezingDraftStore(path).load() is None
    assert path.read_bytes() == data


@pytest.mark.parametrize(
    ("section", "key", "invalid"),
    [
        (None, "schema_version", 2),
        (None, "schema_version", True),
        (None, "results", {}),
        (None, "main", []),
        (None, "variant", False),
        ("main", "category", 123),
        ("main", "product", "Jabłka"),
        ("main", "product", "x" * 1000),
        ("main", "mass_unit", "lb"),
        ("main", "fields", "1234"),
        ("main", "fields", ["1", "2", "3"]),
        ("main", "fields", ["1", 2, "3", "4"]),
        ("main", "fields", ["1" * 1000, "", "", ""]),
        ("variant", "job_id", VARIANT.job_id.upper()),
        ("variant", "updated_at", "2026-11-27"),
        ("variant", "updated_at", "invalid"),
        ("variant", "updated_at", 42),
        ("variant", "source_variant", "C"),
        ("variant", "use_seed", 1),
        ("variant", "form", None),
    ],
)
def test_malformed_records_are_ignored(tmp_path, section, key, invalid):
    path = tmp_path / "draft.json"
    store = FreezingDraftStore(path)
    store.save(FreezingDraft(MAIN, VARIANT))
    payload = json.loads(path.read_text(encoding="utf-8"))
    record = payload[section] if section else payload
    record[key] = invalid
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert store.load() is None


def test_invalid_or_failed_save_preserves_previous_draft(tmp_path, monkeypatch):
    store = FreezingDraftStore(tmp_path / "draft.json")
    previous = FreezingDraft(MAIN)
    store.save(previous)
    with pytest.raises(ValueError):
        store.save(FreezingDraft(replace(MAIN, mass_unit="lb")))
    assert store.load() == previous

    def fail_replace(_source, _target):
        raise OSError("read-only storage")

    monkeypatch.setattr(type(tmp_path), "replace", fail_replace)
    with pytest.raises(OSError):
        store.save(FreezingDraft(None, VARIANT))
    assert store.load() == previous
    assert list(tmp_path.iterdir()) == [store.path]
