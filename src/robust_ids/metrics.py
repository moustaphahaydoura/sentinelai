"""Operating points, calibration, selective outcomes and uncertainty metrics."""
import math

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score, roc_curve


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def summarize(y, alerts, review=None, families=None, held_out=None):
    y = np.asarray(y, dtype=bool)
    review = np.zeros(len(y), dtype=bool) if review is None else np.asarray(review, dtype=bool)
    alert = np.asarray(alerts, dtype=bool)
    tn, fp, fn, tp = (int(mask.sum()) for mask in (~y & ~alert, ~y & alert, y & ~alert, y & alert))
    result = {
        "n": len(y), "tp": tp, "fp": fp, "tn": tn, "fn": fn, "recall": ratio(tp, tp + fn),
        "fpr": ratio(fp, fp + tn), "precision": ratio(tp, tp + fp), "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "abstention": float(review.mean()), "coverage": float((~review).mean()),
        "selective_risk": ratio(int(((alert != y) & ~review).sum()), int((~review).sum())),
        "reviewed_attacks": int((review & y).sum()), "reviewed_benign": int((review & ~y).sum()),
        "attack_alert_or_review": ratio(int(((alert | review) & y).sum()), tp + fn),
    }
    if result["fpr"] is not None and result["recall"] is not None:
        result["prevalence_projection"] = {
            str(rate): {
                "false_alarms_per_10000": (1 - rate) * result["fpr"] * 1e4,
                "precision": ratio(rate * result["recall"], rate * result["recall"] + (1 - rate) * result["fpr"]),
            } for rate in (.001, .01, .05)
        }
    if families is not None:
        labels = np.asarray(families)
        result["family_recall"] = {
            str(family): {"n": int(mask.sum()), "recall": ratio(int((alert & mask).sum()), int(mask.sum()))}
            for family in np.unique(labels[y]) for mask in (y & (labels == family),)
        }
        if held_out is not None:
            unknown = y & (labels == held_out)
            known = y & ~unknown
            result["unknown_support"] = int(unknown.sum())
            result["unknown_recall"] = ratio(int((alert & unknown).sum()), int(unknown.sum()))
            result["known_recall"] = ratio(int((alert & known).sum()), int(known.sum()))
    return result


def operating_points(y, score, recall_targets, fpr_budgets):
    fpr, tpr, thresholds = roc_curve(y, score, drop_intermediate=False)
    points = {}
    for prefix, values in (("recall", recall_targets), ("fpr", fpr_budgets)):
        for value in values:
            if prefix == "recall":
                indices = np.flatnonzero(tpr >= value)
                choice = min(indices, key=lambda i: (fpr[i], -tpr[i], i))
            else:
                indices = np.flatnonzero(fpr <= value)
                choice = min(indices, key=lambda i: (-tpr[i], fpr[i], i))
            points[f"{prefix}_{value:g}"] = {
                "threshold": float(thresholds[choice]) if math.isfinite(thresholds[choice]) else None,
                "fpr": float(fpr[choice]), "recall": float(tpr[choice]),
            }
    return points


def flagged(score, threshold):
    return np.zeros(len(score), dtype=bool) if threshold is None else score >= threshold


def calibration(y, p):
    rows = []
    bins = np.minimum(np.asarray(p * 10, dtype=int), 9)
    for index in range(10):
        mask = bins == index
        if mask.any():
            rows.append({"n": int(mask.sum()), "mean": float(p[mask].mean()), "observed": float(y[mask].mean())})
    return {"brier": float(brier_score_loss(y, p)), "ece": sum(row["n"] * abs(row["mean"] - row["observed"])
                                                             for row in rows) / len(y), "bins": rows}


def ranking(y, score, targets):
    return {
        "average_precision": float(average_precision_score(y, score)),
        "partial_roc_auc_05": float(roc_auc_score(y, score, max_fpr=.05)),
        "retrospective_fpr_at_recall": {
            key: point["fpr"] for key, point in operating_points(y, score, targets, ()).items()
        },
    }


def entropy(p):
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return -(p * np.log2(p) + (1 - p) * np.log2(1 - p))
