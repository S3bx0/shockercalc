import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from tpof.core import FreezingInputs, Product, calculate_freezing
from tpof.mobile.offline_jobs import CoolingJobError, CoolingJobStore, CoolingSnapshot


def _snapshot(mass=100, *, source="catalog", mass_unit="kg", calculated_at=None):
    product = Product(nazwa="Truskawki", kategoria="owoce", c1=3.8, c2=1.9,
                      wodaprocent=90, L1=280)
    inputs = FreezingInputs(masa_kg=mass, T_pocz_C=15, T_konc_C=-18, czas_h=2)
    return CoolingSnapshot.from_results(
        calculate_freezing(inputs, product), source=source, mass_unit=mass_unit,
        calculated_at=calculated_at,
    )


def test_job_round_trips_frozen_results_and_utc_timestamp(tmp_path):
    local_calculation = datetime(2026, 11, 27, 17, tzinfo=timezone(timedelta(hours=1)))
    snapshot = _snapshot(
        mass=1500, source="custom", mass_unit="t", calculated_at=local_calculation,
    )
    expected = CoolingJobStore(tmp_path).create("  Chłodnia północ  ", snapshot)

    reopened = CoolingJobStore(tmp_path).load(expected.id)

    assert reopened == expected
    assert reopened.title == "Chłodnia północ"
    assert reopened.created_at.tzinfo == timezone.utc
    assert reopened.variant_a.product.nazwa == "Truskawki"
    assert reopened.variant_a.inputs.masa_kg == 1500
    assert reopened.variant_a.calculated_at.isoformat() == "2026-11-27T16:00:00+00:00"
    assert reopened.variant_a.results.T_zam_szacunkowy is True
    assert reopened.variant_a.source == "custom"
    assert reopened.variant_a.mass_unit == "t"
    assert reopened.variant_b is None


def test_saving_variant_b_keeps_baseline_and_only_replaces_b(tmp_path):
    store = CoolingJobStore(tmp_path)
    job = store.create("Zlecenie", _snapshot())
    variant = _snapshot(200)
    first = store.save_b(job.id, variant)
    replacement = _snapshot(300)

    updated = store.save_b(job.id, replacement)

    assert store.list_jobs() == [updated]
    assert first.variant_b == variant
    assert updated.variant_a == job.variant_a
    assert updated.variant_b == replacement
    assert updated.variant_b.id != first.variant_b.id


def test_failed_atomic_update_preserves_previous_job(tmp_path, monkeypatch):
    store = CoolingJobStore(tmp_path)
    job = store.create("Zlecenie", _snapshot())
    original = store.save_b(job.id, _snapshot(200))

    def fail_replace(_source, _target):
        raise OSError("device became read-only")

    monkeypatch.setattr(type(tmp_path), "replace", fail_replace)
    with pytest.raises(CoolingJobError):
        store.save_b(job.id, _snapshot(300))

    assert store.load(job.id) == original
    assert list(tmp_path.iterdir()) == [tmp_path / f"{job.id}.json"]


def test_scan_retains_good_jobs_and_reports_corrupt_file(tmp_path):
    store = CoolingJobStore(tmp_path)
    good = store.create("Dobry", _snapshot())
    damaged = store.create("Uszkodzony", _snapshot())
    path = tmp_path / f"{damaged.id}.json"
    path.write_text("{\"variant_a\":", encoding="utf-8")

    with pytest.raises(CoolingJobError):
        store.load(damaged.id)
    with pytest.raises(CoolingJobError):
        store.save_b(damaged.id, _snapshot(200))

    assert store.list_jobs() == [good]
    assert store.scan_jobs().unreadable_ids == (damaged.id,)
    assert path.read_text(encoding="utf-8") == "{\"variant_a\":"


def test_invalid_values_and_future_schema_do_not_silently_load(tmp_path):
    snapshot = _snapshot()
    invalid_result = replace(snapshot.results, P_schladzanie_kW=float("nan"))
    with pytest.raises(ValueError):
        CoolingSnapshot.from_results(invalid_result, source="catalog")

    store = CoolingJobStore(tmp_path)
    job = store.create("Warianty", snapshot)
    target = tmp_path / f"{job.id}.json"
    payload = json.loads(target.read_text(encoding="utf-8"))
    payload["schema_version"] += 1
    target.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(CoolingJobError):
        store.load(job.id)
    with pytest.raises(CoolingJobError):
        store.load("../unknown")


def test_partial_result_file_is_rejected_even_with_valid_json(tmp_path):
    store = CoolingJobStore(tmp_path)
    job = store.create("Warianty", _snapshot())
    target = tmp_path / f"{job.id}.json"
    payload = json.loads(target.read_text(encoding="utf-8"))
    del payload["variant_a"]["results"]["P_schladzanie_kW"]
    target.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(CoolingJobError):
        store.load(job.id)
