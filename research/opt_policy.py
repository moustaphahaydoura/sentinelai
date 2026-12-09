"""Fixed operating points, grouped search ranking and matched-rate diagnostics."""
import numpy as np
from research.protocol import measure, counts_metrics
from research.v2_policy import BUDGETS, RECALL_TARGETS, _scalar_table, select_policy, search_tables, routes


def objectives(y, baseline):
    base = _scalar_table(y, baseline)
    result = {"low": {"kind": "budget", "target": .025}, "balanced": {"kind": "f1"}, "maximum": {"kind": "budget", "target": .18}}
    result.update({f"budget_{b:g}": {"kind": "budget", "target": b} for b in BUDGETS})
    result.update({f"recall_{r:g}": {"kind": "recall", "target": r} for r in RECALL_TARGETS})
    for mode in ("low", "balanced"):
        p = select_policy(base, y, "rf_retuned", result[mode], 2.)
        m = measure(y, baseline >= p["attack"])
        result[f"match_rf_{mode}_fpr"] = {"kind": "budget", "target": m["fpr"]}
        result[f"match_rf_{mode}_recall"] = {"kind": "recall", "target": m["recall"]}
    return result


def scalar_policies(y, scores, objectives):
    table = _scalar_table(y, scores)
    return {op: select_policy(table, y, "rf_retuned", objective, 2.) for op, objective in objectives.items()}


def hybrid_policies(y, rf, anomaly, objectives, family="conditional"):
    table = search_tables(y, rf, anomaly, rf)[family]
    return {op: select_policy(table, y, family, objective, float(np.quantile(anomaly[np.asarray(y) == 0], .995, method="higher")))
            for op, objective in objectives.items()}


def policy_flags(policy, scores, anomaly=None):
    if policy["family"] == "rf_retuned": return np.asarray(scores) >= policy["attack"]
    return routes(policy, scores, anomaly)["alert"]


def combine(records):
    return counts_metrics([sum(r[k] for r in records) for k in ("tn", "fp", "fn", "tp")])


def rank_search(results):
    """Only grouped inner validation metrics enter this parameter-selection rule."""
    feasible = [r for r in results if r["metric"]["fpr"] <= .03]
    if feasible:
        ordered = sorted(feasible, key=lambda r: (-r["metric"]["recall"], r["metric"]["fpr"], r["order"]))
    else:
        ordered = sorted(results, key=lambda r: (r["metric"]["fpr"], -r["metric"]["recall"], r["order"]))
    return ordered[0]["spec"], bool(feasible)
