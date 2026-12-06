"""Reproduce and extend the historical UNSW benchmark in checkpointed folds."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
from tempfile import NamedTemporaryFile
from time import perf_counter

import numpy as np
from sklearn import __version__ as sklearn_version

from src.preprocess import ATTACK_CATEGORIES
from src.robust_ids.audit import drift, explanations, historical
from src.robust_ids.data import ROOT, development, inputs, signatures
from src.robust_ids.metrics import entropy, flagged, operating_points, ranking, summarize
from src.robust_ids.models import anomaly_models, combine, supervised


FAMILIES = tuple(x for x in ATTACK_CATEGORIES if x != "Normal")
DEFAULT_CONFIG = ROOT / "experiments/robust-ids/pilot.json"


def write_json(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False, newline="\n") as stream:
        temporary = Path(stream.name)
        try:
            json.dump(document, stream, indent=2, allow_nan=False)
            stream.write("\n")
        except Exception:
            stream.close()
            temporary.unlink()
            raise
    temporary.replace(path)


def outcome(frame, score, threshold, held=None, review=None):
    return summarize(frame.label, flagged(score, threshold), review, frame.attack_cat, held)


def policies(stage, score, cfg):
    return operating_points(stage.label, score, sorted({.95, *cfg["recall_targets"]}),
                            sorted({cfg["sensitivity_budget"], *cfg["fpr_budgets"]}))


def evaluate(stages, score, strict, cfg, held_out):
    val, test = stages["validation"], stages["test"]
    return {
        "ranking": {name: ranking(frame.label, values, cfg["recall_targets"]) for name, frame, values in (
            ("official", test, score["test"]), ("strict", test.loc[strict], score["test"][strict]))},
        "operating_points": {
            name: {"validation_selection": point,
                   "official": outcome(test, score["test"], point["threshold"], held_out),
                   "strict": outcome(test.loc[strict], score["test"][strict], point["threshold"], held_out)}
            for name, point in policies(val, score["validation"], cfg).items()
        },
    }


def review_levels(p, alert, budgets):
    values = entropy(p)[~alert]
    if not len(values):
        return {str(rate): 1. for rate in budgets}
    return {str(rate): float(np.quantile(values, max(0., 1 - rate * len(p) / len(values)), method="higher"))
            for rate in budgets}


def triage(known, anomaly, deferred, threshold):
    return np.select([flagged(known, threshold), flagged(anomaly, threshold), deferred],
                     ["known", "anomaly", "review"], default="normal")


def selective(stages, p, a, threshold, strict, cfg, held_out):
    val_alert = flagged(np.maximum(p["validation"], a["validation"]), threshold)
    levels = review_levels(p["validation"], val_alert, cfg["review_budgets"])
    test = stages["test"]
    combined = np.maximum(p["test"], a["test"])
    alert = flagged(combined, threshold)
    rows = {}
    for budget, cutoff in levels.items():
        review = (entropy(p["test"]) > cutoff) & ~alert
        rows[budget] = {"entropy_cutoff": cutoff, "official": outcome(test, combined, threshold, held_out, review),
                        "strict": outcome(test.loc[strict], combined[strict], threshold, held_out, review[strict])}
    return rows


def intervals(test, alerts, repetitions, seed):
    rng = np.random.default_rng(seed)
    groups, inverse = np.unique(signatures(test), return_inverse=True)
    y = test.label.to_numpy() == 1
    counts = [np.bincount(inverse, mask.astype(float), minlength=len(groups))
              for mask in (~y, ~y & alerts, y, y & alerts)]
    rates = []
    for _ in range(repetitions):
        select = rng.integers(0, len(groups), len(groups))
        benign, fp, attack, tp = [row[select].sum() for row in counts]
        rates.append((fp / benign, tp / attack))
    bounds = np.quantile(rates, [.025, .975], axis=0).T
    return {"groups": len(groups), "repetitions": repetitions, "fpr_95": bounds[0].tolist(),
            "recall_95": bounds[1].tolist()}


def examples(entry, test, probability, anomaly, threshold, supervised_threshold, entropy_cut, seed):
    uncertain = entropy(probability) > entropy_cut
    verdicts = triage(probability, anomaly, uncertain, threshold)
    sample = {key: int(indices[0]) for key in ("normal", "known", "anomaly", "review")
              for indices in (np.flatnonzero(verdicts == key),) if len(indices)}
    y = test.label.to_numpy() == 1
    flags = flagged(probability, supervised_threshold)
    groups = {"false_positive": ~y & flags, "false_negative": y & ~flags, "true_negative": ~y & ~flags}
    rng = np.random.default_rng(seed)
    error_indices = {key: rng.permutation(np.flatnonzero(mask))[:12] for key, mask in groups.items()}
    population = rng.choice(len(test), min(len(test), 36), replace=False)
    indices = np.unique(np.concatenate([np.asarray(list(sample.values()), dtype=int), population, *error_indices.values()]))
    shap = explanations(entry, test, indices)
    decisions = []
    for key, index in sample.items():
        row = test.iloc[index]
        groups_ranked = sorted(shap[index].items(), key=lambda item: -abs(item[1]))[:5]
        decisions.append({"decision": key, "truth": int(row.label), "family": row.attack_cat,
                          "protocol": row.proto, "service": row.service, "state": row.state,
                          "known_probability": float(probability[index]), "anomaly_percentile": float(anomaly[index]),
                          "entropy": float(entropy(probability[index])),
                          "supervised_shap": [{"feature": f, "value": effect} for f, effect in groups_ranked]})
    global_shap = {}
    for key, selected in {"global": population, **error_indices}.items():
        if not len(selected):
            continue
        first = shap[int(selected[0])]
        features = [
            {"feature": feature, "mean_abs": float(np.mean([abs(shap[int(i)][feature]) for i in selected])),
             "mean_signed": float(np.mean([shap[int(i)][feature] for i in selected]))}
            for feature in first
        ]
        global_shap[key] = {"n": len(selected), "features": sorted(features, key=lambda row: -row["mean_abs"])}
    return {"replay_examples": decisions, "shap_groups": global_shap}


def run_scope(train, test, strict, cfg, held_out):
    started = perf_counter()
    stages = development(train, held_out, cfg["seed"], cfg["development_folds"])
    split = {key: {"n": len(part), "families": part.attack_cat.value_counts().to_dict()} for key, part in stages.items()}
    stages["test"] = test
    closed = held_out is None
    trees = supervised(stages, cfg, closed)
    classifiers = {}
    for name, entry in trees.items():
        classifiers[name] = {"calibrator": entry["calibrator"], "reliability": entry["reliability"],
                             "parameters": entry["parameters"], "efficiency": entry["efficiency"],
                             **evaluate(stages, entry["scores"], strict, cfg, held_out)}
    def validation_cost(key):
        point = classifiers[key]["operating_points"]["recall_0.95"]["validation_selection"]
        return point["fpr"], -point["recall"], key

    winner = min(trees, key=validation_cost)
    probability = trees[winner]["scores"]
    anomalies = anomaly_models(stages, cfg, closed)
    anomaly = anomalies["isolation"]["scores"]
    options = combine(probability, anomaly, anomalies["autoencoder"]["scores"], stages["fusion"].label)
    results = {key: evaluate(stages, score, strict, cfg, held_out) for key, score in options.items()}
    for key, entry in anomalies.items():
        results[key] = {**evaluate(stages, entry["scores"], strict, cfg, held_out),
                        "efficiency": entry["efficiency"], "benign_fit_rows": entry["benign_fit_rows"]}
    budget = f"fpr_{cfg['sensitivity_budget']:g}"
    threshold = results["or"]["operating_points"][budget]["validation_selection"]["threshold"]
    defer = selective(stages, probability, anomaly, threshold, strict, cfg, held_out)
    record = {"held_out_family": held_out, "stages": split, "supervised_selection": winner,
              "supervised": classifiers, "strategies": results, "selective_at_budget": defer,
              "conditional_second_stage_fraction": {
                  key: float(((a >= .95) & (a < .995)).mean()) for key, a in anomaly.items()}}
    if closed:
        reference_threshold = classifiers[winner]["operating_points"]["recall_0.95"]["validation_selection"]["threshold"]
        record["drift_simulation"] = drift(stages, probability, anomaly, reference_threshold, cfg["seed"])
        example_budget = min(defer, key=lambda key: abs(float(key) - .1))
        record["illustrations"] = examples(trees[winner], test, probability["test"], anomaly["test"],
                                           threshold, reference_threshold, defer[example_budget]["entropy_cutoff"],
                                           cfg["seed"])
        if cfg["bootstrap_repetitions"]:
            record["group_bootstrap_strict"] = {
                winner: intervals(test.loc[strict], flagged(probability["test"][strict], reference_threshold),
                                  cfg["bootstrap_repetitions"], cfg["seed"]),
                "or_at_fpr_budget": intervals(test.loc[strict], flagged(options["or"]["test"][strict], threshold),
                                             cfg["bootstrap_repetitions"], cfg["seed"]),
            }
    record["seconds"] = perf_counter() - started
    return record


def macro(results, budget):
    keys = ("rf", "isolation", "autoencoder", "or", "and", "learned", "conditional")
    report = {}
    for key in keys:
        rows = ((scope["supervised"] if key == "rf" else scope["strategies"])[key]["operating_points"][budget]["strict"]
                for name, scope in results.items() if name != "closed")
        evaluated = [row for row in rows if row["unknown_recall"] is not None]
        if evaluated:
            report[key] = {metric: float(np.mean([r[metric] for r in evaluated if r[metric] is not None]))
                           for metric in ("unknown_recall", "known_recall", "fpr")}
            report[key]["families"] = len(evaluated)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--scopes", nargs="+", choices=("closed", *FAMILIES), default=("closed", *FAMILIES))
    parser.add_argument("--checkpoints", type=Path, default=ROOT / "runtime/robust-ids/checkpoints")
    parser.add_argument("--output", type=Path, default=ROOT / "runtime/robust-ids/results.json")
    args = parser.parse_args()
    cfg = json.loads(args.config.read_bytes())
    if args.seed is not None:
        cfg["seed"] = args.seed
    raw_train, test, sources = inputs(args.raw)
    overlap = signatures(test).isin(signatures(raw_train)).to_numpy()
    identity = {
        "config": cfg, "source_sha256": sources,
        "source_code_sha256": hashlib.sha256(b"".join(file.read_bytes() for file in sorted(
            Path(__file__).parent.glob("*.py")))).hexdigest(),
        "software": {"python": platform.python_version(), "scikit_learn": sklearn_version,
                     "numpy": np.__version__, "os": platform.system(), "logical_cpus": os.cpu_count()},
    }
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]
    checkpoint = args.checkpoints / digest
    result = {**identity, "strict_test_rows": int((~overlap).sum()), "scopes": {}}
    if "closed" in args.scopes:
        result["historical_audit"] = historical(raw_train, test, overlap)
    for scope in dict.fromkeys(args.scopes):
        path = checkpoint / f"{scope}.json"
        if path.is_file():
            record = json.loads(path.read_bytes())
            print(f"{scope}: resumed completed checkpoint", flush=True)
        else:
            print(f"{scope}: fitting and evaluating", flush=True)
            record = run_scope(raw_train, test, ~overlap, cfg, None if scope == "closed" else scope)
            write_json(path, record)
            print(f"{scope}: checkpointed in {record['seconds']:.1f}s", flush=True)
        result["scopes"][scope] = record
    result["holdout_macro_strict"] = macro(result["scopes"], f"fpr_{cfg['sensitivity_budget']:g}")
    write_json(args.output, result)


if __name__ == "__main__":
    main()
