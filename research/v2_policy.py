"""Experimental V2 score policies and tuning-only operating-point selection."""
import numpy as np
from sklearn.metrics import roc_curve

from research.protocol import measure

FAMILIES = ("rf_original", "v1_original", "rf_retuned", "joint_or", "conditional", "separate_anomaly", "learned_fusion")
NEW_FAMILIES = ("joint_or", "conditional", "separate_anomaly", "learned_fusion")
FLOORS = (0.0, .10, .25, .40, .60)
NOVEL_QUANTILES = (.90, .95, .98, .99, .995, .999, 1.0)
BUDGETS = (0.0, .001, .005, .01, .02, .025, .03, .05, .075, .10, .15, .18, .25, .5, 1.0)
RECALL_TARGETS = (.80, .90, .95, .98, .99, 1.0)


def fusion_features(attack, novelty):
    r, n = np.asarray(attack, dtype=float), np.asarray(novelty, dtype=float)
    if r.shape != n.shape or not np.isfinite(r).all() or not np.isfinite(n).all():
        raise ValueError("Finite aligned base scores are required")
    clipped = np.clip(r, 1e-6, 1 - 1e-6)
    logit = np.log(clipped / (1 - clipped))
    return np.column_stack([logit, n, logit * n])


def routes(policy, attack, novelty, fusion=None):
    r, n = np.asarray(attack), np.asarray(novelty)
    family, a, c = policy["family"], policy["attack"], policy["anomaly"]
    if family == "learned_fusion":
        if fusion is None:
            raise ValueError("Learned policies require separately computed fusion scores")
        score = np.asarray(fusion)
        alert = score >= a
    elif family in {"joint_or", "v1_original"}:
        score = r
        alert = (r >= a) | (n >= c)
    elif family == "conditional":
        score = r
        alert = (r >= a) | ((r >= policy["floor"]) & (n >= c))
    elif family in {"rf_original", "rf_retuned", "separate_anomaly"}:
        score = r
        alert = r >= a
    else:
        raise ValueError(f"Unknown policy family: {family}")
    investigation = ~alert & (n >= policy["queue"])
    review = ~alert & ~investigation & (score >= policy["review"])
    return {"alert": alert, "investigation": investigation, "review": review}


def channel_metrics(y, channels):
    y = np.asarray(y)
    result = measure(y, channels["alert"])
    for name in ("investigation", "review"):
        flags = channels[name]
        result[name + "_flows"] = int(flags.sum())
        result[name + "_attacks"] = int((flags & (y == 1)).sum())
        result[name + "_normal"] = int((flags & (y == 0)).sum())
    result["alert_or_investigation"] = measure(y, channels["alert"] | channels["investigation"])
    return result


def _scalar_table(y, score):
    fpr, recall, thresholds = roc_curve(y, score, drop_intermediate=False)
    thresholds = np.where(np.isfinite(thresholds), thresholds, 2.0)
    return {"attack": thresholds, "anomaly": np.full(len(thresholds), 2.0),
            "floor": np.zeros(len(thresholds)),
            "fp": np.rint(fpr * np.sum(np.asarray(y) == 0)).astype(np.int64),
            "tp": np.rint(recall * np.sum(np.asarray(y) == 1)).astype(np.int64)}


def search_tables(y, attack, novelty, fusion):
    """Exact RF cutoffs × registered normal-quantile IF cutoffs, with 5 gate floors.

    Counts use intersections; no approximate float confusion counts are used.
    All grids and labels supplied here belong to the inner tuning role only.
    """
    y, r, n = np.asarray(y), np.asarray(attack), np.asarray(novelty)
    if set(np.unique(y)) != {0, 1}:
        raise ValueError("Tuning needs normal and attack examples")
    levels = np.unique(np.r_[r, FLOORS, 0.0, 2.0])
    cutoffs = np.unique(np.r_[np.quantile(n[y == 0], NOVEL_QUANTILES, method="higher"), 2.0])
    ge, intersections, novel = [], [], []
    for label in (0, 1):
        selected = r[y == label]
        ge.append(len(selected) - np.searchsorted(np.sort(selected), levels, side="left"))
        blocks, totals = [], []
        for cutoff in cutoffs:
            values = r[(y == label) & (n >= cutoff)]
            blocks.append(len(values) - np.searchsorted(np.sort(values), levels, side="left"))
            totals.append(len(values))
        intersections.append(np.column_stack(blocks))
        novel.append(np.asarray(totals))
    nr, nc = len(levels), len(cutoffs)
    joint = {"attack": np.repeat(levels, nc), "anomaly": np.tile(cutoffs, nr),
             "floor": np.zeros(nr * nc)}
    for label, key in ((0, "fp"), (1, "tp")):
        joint[key] = (ge[label][:, None] + novel[label][None, :] - intersections[label]).ravel()
    gated = {key: [] for key in ("attack", "anomaly", "floor", "fp", "tp")}
    for floor in FLOORS:
        b = int(np.searchsorted(levels, floor))
        indices = np.flatnonzero(levels >= floor)
        gated["attack"].append(np.repeat(levels[indices], nc))
        gated["anomaly"].append(np.tile(cutoffs, len(indices)))
        gated["floor"].append(np.full(len(indices) * nc, floor))
        for label, key in ((0, "fp"), (1, "tp")):
            gated[key].append((ge[label][indices, None] + intersections[label][b, :][None, :]
                               - intersections[label][indices, :]).ravel())
    conditional = {key: np.concatenate(value) for key, value in gated.items()}
    return {"rf_retuned": _scalar_table(y, r), "joint_or": joint, "conditional": conditional,
            "separate_anomaly": _scalar_table(y, r), "learned_fusion": _scalar_table(y, fusion)}


def select_policy(table, y, family, objective, queue):
    normal, attack_n = int(np.sum(np.asarray(y) == 0)), int(np.sum(np.asarray(y) == 1))
    fp, tp = table["fp"], table["tp"]
    fpr, recall = fp / normal, tp / attack_n
    f1 = np.divide(2 * tp, 2 * tp + fp + attack_n - tp, out=np.zeros_like(tp, dtype=float), where=(tp + fp + attack_n) > 0)
    kind = objective["kind"]
    if kind == "budget":
        eligible = np.flatnonzero(fpr <= objective["target"] + 1e-12)
        primary = -tp
    elif kind == "recall":
        eligible = np.flatnonzero(recall >= objective["target"] - 1e-12)
        primary = fp
    elif kind == "f1":
        eligible = np.arange(len(fp))
        primary = -f1
    else:
        raise ValueError("Unknown tuning objective")
    if not len(eligible):
        raise ValueError("Registered grid has no feasible operating point")
    # Stable ties prefer fewer alarms, more true detections, and a narrower gate.
    keys = (-table["attack"][eligible], -table["floor"][eligible], -table["anomaly"][eligible],
            -tp[eligible], fp[eligible], primary[eligible])
    index = int(eligible[np.lexsort(keys)[0]])
    a = float(table["attack"][index])
    return {"family": family, "attack": a, "anomaly": float(table["anomaly"][index]),
            "floor": float(table["floor"][index]), "review": max(0.0, a - .08),
            "queue": float(2.0 if family == "rf_retuned" else queue),
            "score_space": "uncalibrated_fusion_score" if family == "learned_fusion" else "RF_score",
            "tuning": {"kind": kind, "target": objective.get("target"), "fp": int(fp[index]), "tp": int(tp[index]),
                       "normal": normal, "attacks": attack_n, "policies_searched": len(fp)}}


def objectives(y, attack, novelty, v1_modes):
    """Low uses a preregistered 0.5pp calibration safety margin; outer budget stays 3%."""
    result = {"low": {"kind": "budget", "target": .025}, "balanced": {"kind": "f1"},
              "maximum": {"kind": "budget", "target": .18}}
    for budget in BUDGETS:
        result[f"budget_{budget:g}"] = {"kind": "budget", "target": budget}
    for recall in RECALL_TARGETS:
        result[f"recall_{recall:g}"] = {"kind": "recall", "target": recall}
    y = np.asarray(y)
    for mode in ("balanced", "low"):
        limits = v1_modes[mode]
        for reference, flags in (("v1", (attack >= limits["attack"]) | (novelty >= limits["anomaly"])),
                                 ("rf", attack >= limits["attack"])):
            metric = measure(y, flags)
            result[f"match_{reference}_{mode}_fpr"] = {"kind": "budget", "target": metric["fpr"]}
            result[f"match_{reference}_{mode}_recall"] = {"kind": "recall", "target": metric["recall"]}
    return result


def all_policies(y, attack, novelty, fusion, v1_modes):
    tables = search_tables(y, attack, novelty, fusion)
    registered = objectives(y, attack, novelty, v1_modes)
    policies = {family: {} for family in FAMILIES}
    for mode, limits in v1_modes.items():
        for family in ("rf_original", "v1_original"):
            policies[family][mode] = {"family": family, **{k: float(limits[k]) for k in ("attack", "anomaly", "review")},
                                      "floor": 0.0, "queue": 2.0, "score_space": "RF_score"}
    for family, table in tables.items():
        for op, objective in registered.items():
            quantile = {"maximum": .95, "balanced": .98}.get(op, .995)
            queue = float(np.quantile(np.asarray(novelty)[np.asarray(y) == 0], quantile, method="higher"))
            policies[family][op] = select_policy(table, y, family, objective, queue)
    return policies


def matched_frontier(points):
    """Descriptive interpolation between frozen policies, never a deployment cutoff."""
    points = [{"fpr": 0.0, "recall": 0.0, "operation": "literal_none"},
              *points, {"fpr": 1.0, "recall": 1.0, "operation": "literal_all"}]
    ordered = sorted(points, key=lambda p: (p["fpr"], -p["recall"], p["operation"]))
    frontier, best = [], -1.0
    for point in ordered:
        if point["recall"] > best + 1e-15:
            frontier.append(point)
            best = point["recall"]
    fpr = np.array([p["fpr"] for p in frontier])
    recall = np.array([p["recall"] for p in frontier])
    return {"frontier": frontier,
            "recall_at_fpr": {str(t): float(np.interp(t, fpr, recall)) for t in (.01, .03, .05, .10, .18)},
            "fpr_at_recall": {str(t): float(np.interp(t, recall, fpr)) for t in (.90, .95, .98)},
            "scope": "Evaluation-only interpolation of nondominated, tuning-frozen policies. Values are expected randomized-mixture operating points, not measured integer confusions or deployable thresholds. Sparse V1 uses its 3 original modes; RF-retuned is the stronger comparator."}
