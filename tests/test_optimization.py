import numpy as np
import pandas as pd
import pytest

from research.opt_training import (GROUPS, columns, preprocessor, nested_roles, fit_supervised,
    supervised_scores, fit_if, calibrate_if, if_scores, raw_if, normal_rank)
from research.opt_policy import scalar_policies, policy_flags, rank_search
from src.preprocess import build_preprocessor


@pytest.fixture
def frame():
    rng = np.random.default_rng(2)
    df = pd.DataFrame({c: rng.random(120) for c in sum(GROUPS.values(), [])})
    for c in ("proto", "service", "state"): df[c] = np.tile(["a", "b"], 60)
    df["label"] = np.tile([0, 1], 60)
    df["attack_cat"] = np.where(df.label == 0, "Normal", "Fuzzers")
    return df


def test_all_feature_preprocessing_matches_v1(frame):
    x = frame.drop(columns=["label", "attack_cat"])
    assert np.array_equal(build_preprocessor(frame).fit_transform(x), preprocessor(frame, columns(frame)).fit_transform(x))


def test_ablation_groups_partition_inputs_and_exclude_targets(frame):
    assert len(sum(GROUPS.values(), [])) == len(set(sum(GROUPS.values(), []))) == 40
    for name in GROUPS:
        selected = columns(frame, "drop_" + name)
        assert not set(selected) & set(GROUPS[name])
        x = frame[selected]
        assert np.isfinite(preprocessor(frame, selected).fit_transform(x)).all()
    assert columns(frame, "ttl_only") == GROUPS["ttl"]


def test_nested_search_excludes_outer_roles_and_duplicate_groups(frame):
    groups = np.repeat(np.arange(60), 2)
    fitting = np.arange(96)
    roles = nested_roles(frame, fitting, groups, 0)
    held = []
    for role in roles:
        assert set(np.concatenate(list(role.values()))) == set(fitting)
        for a, b in (("fit", "calibrate"), ("fit", "validation"), ("calibrate", "validation")):
            assert not set(groups[role[a]]) & set(groups[role[b]])
        held.extend(role["validation"])
    assert sorted(held) == list(fitting)


def test_supervised_model_does_not_use_family_as_input(frame):
    spec = {"id": "tiny", "type": "rf", "n_estimators": 8, "max_depth": 3}
    model = fit_supervised(frame, spec)
    scores = supervised_scores(model, frame)
    assert not set(model["columns"]) & {"label", "attack_cat"}
    assert np.array_equal(scores, supervised_scores(model, frame.assign(label=1-frame.label, attack_cat="Other")))


def test_if_fits_only_normal_rows_and_unknown_context_falls_back(frame):
    spec = {"id": "tiny", "features": "behavior", "n_estimators": 8, "max_samples": 20, "context": "service"}
    model = fit_if(frame.iloc[:80], spec, min_context=5)
    assert model["normal_fit_rows"] == 40
    assert set(model["local"]) == {"a"}
    reference = calibrate_if(model, frame.iloc[80:100], min_reference=5)
    test = frame.iloc[100:].copy()
    test["service"] = "unseen"
    expected = normal_rank(reference["global"], raw_if(model["global"], test, model["columns"]))
    assert np.array_equal(if_scores(model, reference, test), expected)
    altered = frame.iloc[80:100].copy()
    altered.loc[altered.label == 1, "sbytes"] = 1e10
    assert np.array_equal(calibrate_if(model, altered, 5)["global"], reference["global"])


def test_thresholds_respect_calibration_budget_and_rank_ignores_test_metrics():
    y, score = np.array([0, 0, 0, 1, 1, 1]), np.array([.1, .3, .5, .2, .7, .9])
    policy = scalar_policies(y, score, {"low": {"kind": "budget", "target": 0}})["low"]
    assert not policy_flags(policy, score)[y == 0].any()
    a = {"spec": {"id": "a"}, "order": 0, "metric": {"fpr": .02, "recall": .8}, "historical_recall": 0}
    b = {"spec": {"id": "b"}, "order": 1, "metric": {"fpr": .04, "recall": .99}, "historical_recall": 1}
    assert rank_search([a, b]) == ({"id": "a"}, True)


def test_workflow_only_requests_training_partition(monkeypatch):
    import research.optimize as workflow
    calls = []
    monkeypatch.setattr(workflow, "digest", lambda _: "training-hash")
    def loader(name):
        calls.append(name)
        raise RuntimeError("stop at dataset access")
    monkeypatch.setattr(workflow, "load_partition", loader)
    with pytest.raises(RuntimeError, match="stop at dataset"):
        workflow.development_data({"training_sha256": "training-hash"})
    assert calls == ["training"]


def test_xgboost_cpu_hist_fits_with_identical_input_boundary(frame):
    spec = {"id": "tiny_xgb", "type": "xgb", "n_estimators": 8, "max_depth": 2, "learning_rate": .1}
    model = fit_supervised(frame, spec)
    values = supervised_scores(model, frame)
    assert np.isfinite(values).all() and ((values >= 0) & (values <= 1)).all()
    assert model["columns"] == columns(frame)


def test_inner_score_checkpoint_rejects_changed_memberships(frame, tmp_path, monkeypatch):
    import research.optimize as workflow
    monkeypatch.setattr(workflow, "fit_supervised", lambda *_: None)
    monkeypatch.setattr(workflow, "supervised_scores", lambda _, rows: np.full(len(rows), .5))
    role = {"fit": np.arange(60), "calibrate": np.arange(60, 90), "validation": np.arange(90, 120)}
    path = tmp_path / "inner.npz"
    workflow.fit_checkpoint(frame, role, {}, path, {"recipe_hash": "fixed"})
    wrong = {**role, "calibrate": np.arange(61, 90)}
    with pytest.raises(AssertionError): workflow.fit_checkpoint(frame, wrong, {}, path, {"recipe_hash": "fixed"})
