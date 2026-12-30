from dataclasses import replace
from unittest.mock import Mock, call
from uuid import uuid4

import pytest

from tpof.core import FreezingInputs, Product, calculate_freezing
from tpof.mobile.freezing_draft import FreezingForm, VariantDraft
from tpof.mobile.offline_jobs import CoolingJobStore, CoolingSnapshot
from tpof.mobile.offline_jobs_controller import OfflineJobsController


def _snapshot(name):
    product = Product(nazwa=name, kategoria="owoce", c1=3.8, c2=1.9, wodaprocent=90, L1=280)
    inputs = FreezingInputs(masa_kg=100, T_pocz_C=15, T_konc_C=-18, czas_h=2)
    return CoolingSnapshot.from_results(calculate_freezing(inputs, product), source="custom")


@pytest.fixture
def saved(tmp_path):
    store = CoolingJobStore(tmp_path)
    return store, store.create("Chłodnia", _snapshot("Truskawki"))


def _draft(job, source="A"):
    seed = job.variant_a if source == "A" else job.variant_b
    form = FreezingForm("owoce", seed.product.nazwa, "t", ("0,25", "", "-", "3"))
    return VariantDraft(job.id, job.updated_at.isoformat(), source, True, form)


def _controller(store, form):
    calculator = Mock()
    view = Mock()
    changes = []
    jobs = OfflineJobsController(
        store=store, view=view, calculator=calculator, translate=str,
        show_message=pytest.fail, export=pytest.fail,
        on_variant_changed=lambda: changes.append(jobs.capture_variant(form, use_seed=True)),
    )
    return jobs, calculator, view, changes


def test_clone_captures_original_revision_until_cancel(saved):
    store, job = saved
    draft = _draft(job)
    jobs, calculator, view, changes = _controller(store, draft.form)
    assert jobs.capture_variant(draft.form, use_seed=True) is None
    jobs.open_jobs()
    view.open_list.call_args.kwargs["on_open"](job)
    view.open_detail.call_args.kwargs["on_clone"](job)
    assert changes == [draft]

    updated = store.save_b(job.id, _snapshot("Maliny"))
    assert jobs.capture_variant(draft.form, use_seed=True) == draft
    assert not jobs.restore_variant(_draft(updated, "B"))
    jobs.open_jobs()
    assert changes == [draft, None]
    assert calculator.mock_calls == [
        call.begin_job_variant(job.title, job.variant_a, source_variant="A"),
        call.end_job_variant(),
    ]
    assert store.load(job.id) == updated


@pytest.mark.parametrize(("source", "use_seed"), [("A", True), ("B", True), ("B", False)])
def test_restore_forwards_unfinished_fields_without_calculating_or_saving(saved, source, use_seed):
    store, job = saved
    saved_b = store.save_b(job.id, _snapshot("Maliny"))
    draft = _draft(saved_b, source)
    seed = saved_b.variant_a if source == "A" else saved_b.variant_b
    if not use_seed:
        draft = replace(draft, use_seed=False, form=replace(draft.form, product="Jabłka"))
    jobs, calculator, _view, changes = _controller(store, draft.form)

    assert jobs.restore_variant(draft)
    assert jobs.capture_variant(draft.form, use_seed=use_seed) == draft
    assert len(changes) == 1
    assert calculator.mock_calls == [
        call.begin_job_variant(job.title, seed, source_variant=source),
        call.restore_variant_fields(draft.form, use_seed=use_seed),
    ]
    assert store.list_jobs() == [saved_b]


@pytest.mark.parametrize("reason", ["missing", "stale", "no_b", "category", "product", "corrupt"])
def test_unusable_variant_leaves_calculator_and_saved_job_alone(saved, reason):
    store, job = saved
    draft = _draft(job)
    path = store.path / f"{job.id}.json"
    if reason == "missing":
        draft = replace(draft, job_id=str(uuid4()))
    elif reason == "stale":
        draft = replace(draft, updated_at="2020-01-01T00:00:00+00:00")
    elif reason == "no_b":
        draft = replace(draft, source_variant="B")
    elif reason in ("category", "product"):
        draft = replace(draft, form=replace(draft.form, **{reason: "Other"}))
    else:
        path.write_text("{", encoding="utf-8")
    original = path.read_bytes()
    jobs, calculator, view, changes = _controller(store, draft.form)

    assert not jobs.restore_variant(draft)
    assert jobs.capture_variant(draft.form, use_seed=True) is None
    assert not calculator.mock_calls
    assert not view.mock_calls
    assert not changes
    assert path.read_bytes() == original
