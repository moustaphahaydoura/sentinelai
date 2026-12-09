import numpy as np
import pytest

from research.v2_policy import (all_policies, channel_metrics, fusion_features,
                                matched_frontier, routes, search_tables, select_policy)


def scores():
    return np.array([0, 0, 0, 1, 1, 1]), np.array([.1, .4, .8, .3, .7, .95]), np.array([.8, .4, .2, .9, .6, .3])


def test_joint_count_search_matches_boolean_predictions():
    y, r, n = scores()
    tables = search_tables(y, r, n, r)
    for family in ("joint_or", "conditional"):
        table = tables[family]
        for i in range(len(table["fp"])):
            policy = {k: float(table[k][i]) for k in ("attack", "anomaly", "floor")}
            policy.update(family=family, queue=.6, review=.2)
            flags = routes(policy, r, n)["alert"]
            assert table["fp"][i] == int(((y == 0) & flags).sum())
            assert table["tp"][i] == int(((y == 1) & flags).sum())


def test_selection_respects_budget_and_recall_constraints():
    y, r, n = scores()
    table = search_tables(y, r, n, r)["conditional"]
    for objective in ({"kind": "budget", "target": 0}, {"kind": "recall", "target": 1}):
        policy = select_policy(table, y, "conditional", objective, .6)
        metric = channel_metrics(y, routes(policy, r, n))
        if objective["kind"] == "budget": assert metric["fp"] == 0
        else: assert metric["fn"] == 0


def test_investigation_is_not_counted_as_immediate_attack_detection():
    policy = {"family": "separate_anomaly", "attack": .9, "anomaly": 2., "floor": 0., "queue": .6, "review": .8}
    y, r, n = scores()
    result = routes(policy, r, n)
    assert not (result["alert"] & result["investigation"]).any()
    assert not (result["review"] & (result["alert"] | result["investigation"])).any()
    metric = channel_metrics(y, result)
    assert metric["tp"] == 1 and metric["fn"] == 2
    assert metric["investigation_attacks"] == 2


def test_split_queue_and_rf_retuned_have_identical_immediate_predictions():
    y, r, n = scores()
    limits = {m: {"attack": .7, "anomaly": .6, "review": .62} for m in ("maximum", "balanced", "low")}
    policies = all_policies(y, r, n, r, limits)
    for op in policies["rf_retuned"]:
        a = routes(policies["rf_retuned"][op], r, n)["alert"]
        b = routes(policies["separate_anomaly"][op], r, n)["alert"]
        assert np.array_equal(a, b)


def test_fusion_features_handle_extreme_probabilities_and_reject_nan():
    assert np.isfinite(fusion_features([0, 1], [.4, .6])).all()
    with pytest.raises(ValueError): fusion_features([float("nan")], [.4])


def test_learned_policy_cannot_silently_use_rf_score():
    with pytest.raises(ValueError, match="fusion scores"):
        routes({"family": "learned_fusion", "attack": .5, "anomaly": 2., "review": .4, "queue": .6}, [.9], [.4])


def test_matched_frontier_is_explicitly_interpolated_not_integer_metrics():
    curve = matched_frontier([{"fpr": .02, "recall": .8, "operation": "a"}, {"fpr": .04, "recall": 1., "operation": "b"}])
    assert curve["recall_at_fpr"]["0.03"] == pytest.approx(.9)
    assert curve["fpr_at_recall"]["0.9"] == pytest.approx(.03)
    assert "confusion_matrix" not in curve


def test_meta_oof_excludes_duplicate_groups_and_outer_rows(tmp_path):
    import pandas as pd
    from research.v2_training import crossfit
    frame = pd.DataFrame({"x": np.repeat(np.arange(24), 2), "label": np.tile([0, 1], 24),
                          "attack_cat": np.tile(["Normal", "Generic"], 24)})
    groups = frame.x.to_numpy(dtype=np.uint64)
    fit_rows = np.arange(40)
    calls = []

    def fit(training):
        calls.append(set(training.x))
        assert max(training.index) < 40
        return set(training.x)

    def score(seen, held):
        assert not seen.intersection(set(held.x))
        assert max(held.index) < 40
        return np.full(len(held), .5), np.full(len(held), .6)

    a, n, audit = crossfit(frame, fit_rows, groups, tmp_path, "recipe", fit_fn=fit, score_fn=score, log=lambda _: None)
    assert len(calls) == 3 and len(a) == 40
    assert audit["coverage_min"] == audit["coverage_max"] == 1
    # Reusing scores generated for a different role is rejected.
    with pytest.raises(ValueError, match="another fitting role"):
        crossfit(frame, np.arange(42), groups, tmp_path, "recipe", fit_fn=fit, score_fn=score)


def test_logistic_meta_scaler_is_fitted_from_supplied_oof_scores_only():
    from research.v2_training import fit_fusion
    r = np.array([.1, .2, .8, .9])
    n = np.array([.4, .5, .6, .7])
    model = fit_fusion(r, n, np.array([0, 0, 1, 1]))
    assert np.allclose(model[0].mean_, fusion_features(r, n).mean(axis=0))


def test_historical_loader_checks_freeze_before_any_dataset_access(monkeypatch):
    import research.v2 as workflow
    calls = []

    def reject(_):
        calls.append("freeze")
        raise ValueError("not frozen")

    monkeypatch.setattr(workflow, "verify_freeze", reject)
    monkeypatch.setattr(workflow, "load_partition", lambda _: calls.append("dataset"))
    monkeypatch.setattr(workflow, "digest", lambda _: calls.append("hash"))
    with pytest.raises(ValueError, match="not frozen"):
        workflow.load_historical({})
    assert calls == ["freeze"]


def test_joint_and_conditional_search_counts_equal_direct_predictions():
    from research.v2_policy import search_tables
    rng = np.random.default_rng(7)
    y = np.tile([0, 1], 20)
    r, n = rng.random(40), rng.random(40)
    tables = search_tables(y, r, n, r)
    for family in ("joint_or", "conditional"):
        table = tables[family]
        for index in rng.integers(0, len(table["fp"]), 30):
            policy = {"family": family, **{k: table[k][index] for k in ("attack", "anomaly", "floor")},
                      "queue": 2., "review": 2.}
            measured = channel_metrics(y, routes(policy, r, n))
            assert measured["fp"] == table["fp"][index]
            assert measured["tp"] == table["tp"][index]
