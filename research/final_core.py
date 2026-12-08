"""Nested feature/parameter selection and typed operating policies for final research."""
import numpy as np
from sklearn.ensemble import RandomForestClassifier, IsolationForest

from research.opt_training import columns, preprocessor, calibrate_if, if_scores, raw_if, RF_GRID
from research.opt_policy import scalar_policies, hybrid_policies, combine
from research.protocol import measure

SEEDS = (42, 1729, 2026)
MODES = ("low", "balanced", "maximum")
CANDIDATES = [{"id": subset + "__" + p["id"], "subset": subset, "params": p}
              for subset in ("all", "drop_timing") for p in (RF_GRID[0], RF_GRID[2])]
QUEUE_BUDGETS = (.001, .0025, .005, .01)
SERVICE_SPEC = {"id": "service_if", "features": "behavior", "n_estimators": 200, "max_samples": 512, "context": "service"}


def fit_rf(frame, candidate, seed):
    spec, subset = candidate["params"], candidate["subset"]
    selected = columns(frame, subset)
    pre = preprocessor(frame, selected).fit(frame[selected])
    params = {k: v for k, v in spec.items() if k not in {"id", "type"}}
    model = RandomForestClassifier(**params, random_state=seed, n_jobs=4)
    model.fit(pre.transform(frame[selected]), frame.label, sample_weight=np.ones(len(frame)))
    model.n_jobs = 1
    return {"pre": pre, "model": model, "columns": selected, "spec": spec, "feature_set": subset,
            "seed": seed, "candidate": candidate}


def rf_scores(model, frame):
    values = model["model"].predict_proba(model["pre"].transform(frame[model["columns"]]))[:, 1]
    if not np.isfinite(values).all(): raise ValueError("Nonfinite RF predictions")
    return values


def fit_anomaly(frame, seed, service=True):
    normal = frame.loc[frame.label == 0]
    spec = SERVICE_SPEC if service else {"id": "global_if", "features": "all", "n_estimators": 120, "max_samples": 512}
    selected = columns(frame, spec["features"])
    def single(rows):
        pre = preprocessor(rows, selected).fit(rows[selected])
        model = IsolationForest(n_estimators=spec["n_estimators"], max_samples=min(spec["max_samples"], len(rows)), random_state=seed, n_jobs=4)
        model.fit(pre.transform(rows[selected]))
        return {"pre": pre, "model": model, "normal_fit_rows": len(rows)}
    bundle = {"global": single(normal), "local": {}, "columns": selected, "spec": spec,
              "normal_fit_rows": len(normal), "seed": seed}
    if service:
        counts = normal.service.value_counts()
        for key in counts[counts >= 400].head(8).index:
            bundle["local"][str(key)] = single(normal.loc[normal.service == key])
    return bundle


def select_candidate(records, no_timing_only=False):
    records = [r for r in records if not no_timing_only or r["candidate"]["subset"] == "drop_timing"]
    feasible = [r for r in records if r["metric"]["fpr"] <= .03]
    pool = feasible or records
    def key(r):
        primary = (-r["metric"]["recall"], r["metric"]["fpr"]) if feasible else (r["metric"]["fpr"], -r["metric"]["recall"])
        return (*primary, 31 if r["candidate"]["subset"] == "drop_timing" else 40, r["order"])
    selected = min(pool, key=key)
    return selected["candidate"], bool(feasible)


def scalar_operating_policies(y, scores, objectives):
    old = scalar_policies(y, scores, objectives)
    return {op: {"kind": "scalar", "attack": p["attack"], "anomaly": 2., "floor": 0.,
                 "score_space": "uncalibrated_RF_binary_score", "calibration": p["tuning"]} for op, p in old.items()}


def conditional_operating_policies(y, scores, novelty, objectives):
    old = hybrid_policies(y, scores, novelty, objectives)
    return {op: {"kind": "conditional", "attack": p["attack"], "anomaly": p["anomaly"], "floor": p["floor"],
                 "score_space": "RF_and_raw_negative_global_IF_score", "calibration": p["tuning"]} for op, p in old.items()}


def alerts(policy, scores, novelty=None):
    r = np.asarray(scores)
    if policy["kind"] == "scalar": return r >= policy["attack"]
    if novelty is None: raise ValueError("Hybrid requires anomaly scores")
    n = np.asarray(novelty)
    if policy["kind"] == "or": return (r >= policy["attack"]) | (n >= policy["anomaly"])
    if policy["kind"] == "conditional": return (r >= policy["attack"]) | ((r >= policy["floor"]) & (n >= policy["anomaly"]))
    raise ValueError("Unsupported operating policy")


def queue_cutoff(scores, eligible, denominator, budget):
    """Choose a cutoff using only the eligible calibration score distribution."""
    values = np.sort(np.asarray(scores)[np.asarray(eligible, bool)])
    if denominator <= 0 or not 0 <= budget <= 1: raise ValueError("Invalid queue calibration budget")
    levels = np.unique(np.r_[values, 2.])
    counts = len(values) - np.searchsorted(values, levels, side="left")
    feasible = levels[counts <= int(np.floor(budget*denominator + 1e-12))]
    return float(feasible[0])


def queue_flags(scores, cutoff, immediate):
    return ~np.asarray(immediate, bool) & (np.asarray(scores) >= cutoff)


def queue_metrics(y, queued, immediate):
    y, q, a = np.asarray(y, bool), np.asarray(queued, bool), np.asarray(immediate, bool)
    if (q & a).any(): raise ValueError("Investigation queue must exclude immediate alerts")
    attacks, normal, missed = int((q & y).sum()), int((q & ~y).sum()), int((~a & y).sum())
    nonalerts = int((~a).sum())
    baseline = missed/nonalerts if nonalerts else 0.
    precision = attacks/int(q.sum()) if q.any() else None
    return {"flows": len(y), "attacks_total": int(y.sum()), "normal_total": int((~y).sum()),
            "immediate_misses": missed, "nonalert_flows": nonalerts, "queued": int(q.sum()),
            "queue_attacks": attacks, "queue_normal": normal, "precision": precision,
            "missed_attack_recovery": attacks/missed if missed else None,
            "normal_queue_rate": normal/int((~y).sum()) if (~y).any() else None,
            "cases_per_1000_flows": 1000*int(q.sum())/len(y) if len(y) else 0.,
            "nonalert_attack_prevalence": baseline,
            "enrichment_vs_random_nonalerts": precision/baseline if precision is not None and baseline else None}


def metrics_from_float_counts(cells):
    tn, fp, fn, tp = np.asarray(cells, float)
    ratio = lambda a,b: float(a/b) if b else 0.
    return {"accuracy": ratio(tn+tp, tn+fp+fn+tp), "precision": ratio(tp,tp+fp), "recall": ratio(tp,tp+fn),
            "f1": ratio(2*tp,2*tp+fp+fn), "fpr": ratio(fp,tn+fp)}


def paired_seed_group_intervals(y, candidate, reference, groups, replicates=200):
    """Resample groups jointly across seeds; never count 3N rows as independent."""
    y = np.asarray(y, int)
    candidate, reference = np.asarray(candidate, bool), np.asarray(reference, bool)
    _, inverse = np.unique(groups, return_inverse=True)
    ng, ns = int(inverse.max())+1, candidate.shape[0]
    blocks = []
    for flags in (candidate, reference):
        block = np.zeros((ns, ng, 4), np.int32)
        for s in range(ns): np.add.at(block[s], (inverse, y*2 + flags[s].astype(int)), 1)
        blocks.append(block)
    rng = np.random.default_rng(20261209)
    values = {"delta":[],"candidate":[],"reference":[]}
    for _ in range(replicates):
        g, seeds = rng.integers(0, ng, ng), rng.integers(0, ns, ns)
        left, right = [metrics_from_float_counts(b[seeds][:,g].sum(axis=(0,1))) for b in blocks]
        values["delta"].append({k:left[k]-right[k] for k in left})
        values["candidate"].append(left); values["reference"].append(right)
    return {part:{k:[float(x) for x in np.quantile([r[k] for r in rows],[.025,.975])] for k in rows[0]} for part,rows in values.items()}
