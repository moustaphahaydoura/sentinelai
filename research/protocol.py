"""Fixed grouped development protocol. Test data never enter these functions."""
from hashlib import sha256
import json

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold

from src.sentinel_experiments import feature_keys, pick_modes

OUTER_SEED = 42
INNER_SEED = 20261207
N_SPLITS = 5
METRICS = ("accuracy", "precision", "recall", "f1", "fpr", "macro_f1")
MODES = ("maximum", "balanced", "low")
DETECTORS = ("supervised", "anomaly", "hybrid")


def counts_metrics(counts):
    tn, fp, fn, tp = [int(v) for v in counts]
    ratio = lambda a, b: a / b if b else 0.0
    precision, recall = ratio(tp, tp + fp), ratio(tp, tp + fn)
    f1 = ratio(2 * tp, 2 * tp + fp + fn)
    return {"n": tn + fp + fn + tp, "tn": tn, "fp": fp, "fn": fn, "tp": tp,
            "accuracy": ratio(tn + tp, tn + fp + fn + tp), "precision": precision,
            "recall": recall, "f1": f1, "fpr": ratio(fp, tn + fp),
            "macro_f1": (f1 + ratio(2 * tn, 2 * tn + fp + fn)) / 2,
            "confusion_matrix": [[tn, fp], [fn, tp]]}


def measure(y, flags):
    return counts_metrics(confusion_matrix(y, flags, labels=[0, 1]).ravel())


def decisions(attack, anomaly, limits):
    supervised = np.asarray(attack) >= limits["attack"]
    novel = np.asarray(anomaly) >= limits["anomaly"]
    return {"supervised": supervised, "anomaly": novel, "hybrid": supervised | novel}


def score_table(y, attack, anomaly, modes):
    return {mode: {detector: measure(y, flags) for detector, flags in
                   decisions(attack, anomaly, limits).items()} for mode, limits in modes.items()}


def assert_disjoint(groups, *roles):
    seen = set()
    for role in roles:
        current = set(np.asarray(groups)[np.asarray(role, dtype=int)].tolist())
        if seen.intersection(current):
            raise ValueError("Cleaned feature groups overlap between evaluation roles")
        seen.update(current)


def make_folds(frame, n_splits=N_SPLITS):
    """Outer family-stratified group folds, inner group-only threshold holdout.

    Inner GroupShuffleSplit test_size is a fraction of groups, not rows. Seeds,
    row order and memberships are persisted; preprocessing is not fitted here.
    """
    groups = feature_keys(frame).to_numpy(dtype=np.uint64)
    outer = StratifiedGroupKFold(n_splits, shuffle=True, random_state=OUTER_SEED)
    folds = []
    assignment = np.full(len(frame), -1, dtype=np.int16)
    for fold, (pool, evaluation) in enumerate(outer.split(frame, frame.attack_cat, groups)):
        inner = GroupShuffleSplit(n_splits=1, test_size=.20, random_state=INNER_SEED + fold)
        fit_local, tune_local = next(inner.split(pool, groups=groups[pool]))
        fit, tune = pool[fit_local], pool[tune_local]
        assert_disjoint(groups, fit, tune, evaluation)
        if set(frame.iloc[fit].label) != {0, 1} or set(frame.iloc[tune].label) != {0, 1}:
            raise ValueError("An inner role lacks a binary class; protocol must be revised before evaluation")
        assignment[evaluation] = fold
        folds.append({"fit": fit, "tune": tune, "evaluation": evaluation, "outer_pool": pool})
    if (assignment < 0).any():
        raise ValueError("Every development record must be evaluated once")
    membership = [groups.astype("<u8").tobytes(), assignment.astype("<i2").tobytes()]
    for fold in folds:
        for role in ("fit", "tune", "evaluation"):
            membership.append(np.asarray(fold[role], dtype="<i8").tobytes())
    return folds, assignment, sha256(b"".join(membership)).hexdigest()


def inner_thresholds(frame, fit_rows, tune_rows, evaluation_rows, attack, anomaly):
    """Only inner-tuning labels/scores may be passed into the existing v1 picker."""
    assert_disjoint(feature_keys(frame).to_numpy(), fit_rows, tune_rows, evaluation_rows)
    if len(attack) != len(tune_rows) or len(anomaly) != len(tune_rows):
        raise ValueError("Threshold scores must cover only the inner tuning rows")
    return pick_modes(frame.iloc[tune_rows].label.to_numpy(), np.asarray(attack), np.asarray(anomaly))


def compare_metrics(actual, expected, location, tolerance=1e-12):
    rows = []
    for key in ("n", "tn", "fp", "fn", "tp", *METRICS):
        delta = float(actual[key]) - float(expected[key])
        rows.append({"location": location, "metric": key, "expected": expected[key],
                     "reproduced": actual[key], "delta": delta,
                     "matches": abs(delta) <= (0 if key in {"n", "tn", "fp", "fn", "tp"} else tolerance)})
    return rows


def grouped_bootstrap(y, flags, groups, replicates=200, seed=INNER_SEED):
    """Cluster bootstrap of fixed OOF predictions; does not refit models."""
    _, inverse = np.unique(np.asarray(groups), return_inverse=True)
    n_groups = int(inverse.max()) + 1
    outcomes = np.asarray(y, dtype=int) * 2 + np.asarray(flags, dtype=int)
    cells = np.zeros((n_groups, 4), dtype=np.int64)
    np.add.at(cells, (inverse, outcomes), 1)
    rng = np.random.default_rng(seed)
    samples = []
    for _ in range(replicates):
        selected = rng.integers(0, n_groups, n_groups)
        samples.append(counts_metrics(cells[selected].sum(axis=0)))
    return {key: [float(v) for v in np.quantile([row[key] for row in samples], [.025, .975])]
            for key in METRICS}


def protocol_spec(data_hashes, split_digest):
    return {
        "id": "sentinel-baseline-grouped-v1-20261207", "schema": 1,
        "data_sha256": data_hashes, "split_semantic_sha256": split_digest,
        "group_key": "pandas hash of 40 cleaned input features, excluding both targets and dropped IDs/sequence numbers",
        "training_deduplication": "Exact cleaned rows including targets; retain conflicting feature groups together",
        "outer": {"method": "StratifiedGroupKFold", "folds": N_SPLITS,
                  "stratify": "attack_cat", "seed": OUTER_SEED},
        "inner_threshold_holdout": {"method": "GroupShuffleSplit", "group_fraction": .20,
                                    "seed": f"{INNER_SEED} + outer_fold", "stratified": False},
        "preprocessing": "Fit RF preprocessing on inner fitting rows; fit IF preprocessing and IF on normal inner fitting rows only",
        "baseline_hyperparameters": {"forest": {"n_estimators": 200, "max_depth": 20, "random_state": 42},
                                     "isolation": {"n_estimators": 120, "max_samples": 512, "random_state": 42}},
        "threshold_policy": "Unchanged v1 pick_modes on inner tuning rows only; quantiles .95/.98/.995 and existing attack grid",
        "primary_comparison": "Low-mode recall subject to observed pooled outer FPR <= .03; if infeasible report no feasible candidate",
        "secondary": ["Balanced F1", "Maximum recall", "per-family recall", "incremental TP/FP", "all confusion matrices", "latency"],
        "future_v2_selection": "Select candidate hyperparameters with grouped inner CV inside fitting rows; optional calibration uses fitting-only OOF scores; tune thresholds on reserved inner rows. Outer results cannot tune a fold's model.",
        "final_fit": "Freeze configuration first; fit development fitting role and select thresholds on the fixed development tuning role (outer fold 0 pool/evaluation used by original v1). Do not refit on tuning labels without new OOF calibration/threshold protocol.",
        "historical_benchmarks": {"official": "All published test rows", "strict": "Test rows without feature peers anywhere in official training",
                                  "use": "Post-freeze historical comparison only; never fitting, calibration or threshold selection",
                                  "limitation": "Both populations have already been examined; neither is a newly untouched confirmatory test"},
        "future_final_gate": "Freeze candidate parameters, artifacts and thresholds before historical-test evaluation. Log every access. Independent time/site data are required for a genuinely new confirmatory claim.",
        "uncertainty": "Report fold SD and 200-replicate group bootstrap of fixed OOF predictions; no temporal independence or full retraining uncertainty claim",
        "no_deployment": True,
    }


def canonical_hash(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
