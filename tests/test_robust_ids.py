import numpy as np
import pandas as pd

from src.robust_ids.audit import shift_index
from src.robust_ids.data import development, signatures
from src.robust_ids.experiment import triage
from src.robust_ids.metrics import calibration, flagged, operating_points, summarize


def test_family_excluded_and_duplicates_grouped_before_any_development_stage():
    rows = pd.DataFrame({"counter": np.repeat(np.arange(240), 2)})
    rows["attack_cat"] = np.repeat(["Normal", "Exploits", "DoS"], 160)
    rows["label"] = rows.attack_cat.ne("Normal").astype(int)
    sections = development(rows, "DoS", seed=42, folds=8)
    seen = set()
    for frame in sections.values():
        assert "DoS" not in set(frame.attack_cat)
        keys = set(signatures(frame))
        assert keys.isdisjoint(seen)
        seen.update(keys)
    assert len(seen) == 160


def test_matched_budget_respects_inclusive_ties():
    y = np.array([0, 0, 1, 1])
    scores = np.array([.8, .2, .8, .9])
    points = operating_points(y, scores, [.95], [.05])
    assert points["fpr_0.05"]["threshold"] == .9
    assert points["recall_0.95"]["fpr"] == .5
    assert not flagged(scores, None).any()


def test_confident_benign_score_can_trigger_anomaly_and_reviews_remain_in_metrics():
    decisions = triage(np.array([.01, .80, .42, .05]), np.array([.92, .02, .02, .20]),
                       np.array([False, False, True, False]), .75)
    assert decisions.tolist() == ["anomaly", "known", "review", "normal"]
    result = summarize([1, 1, 1, 0], np.isin(decisions, ["known", "anomaly"]), decisions == "review")
    assert result["recall"] == 2/3
    assert result["coverage"] == .75
    assert result["attack_alert_or_review"] == 1


def test_calibration_handles_unit_probability_and_shift_uses_the_reference():
    result = calibration(np.array([0, 1]), np.array([0., 1.]))
    assert result["brier"] == result["ece"] == 0
    assert len(result["bins"]) == 2
    reference = np.arange(1000)
    assert shift_index(reference, reference) == 0
    assert shift_index(reference, reference + 300) > .25
