"""Run matched Random Forest baselines on separate NetFlow v3 environments."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
from time import perf_counter

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score

from src.netflow_v3.config import DEFAULT_CONFIG, DEFAULT_INPUT, load_config
from src.netflow_v3.pipeline import audit_domains, exclude_family, load_domains
from src.netflow_v3.schema import ALIGNABLE_FEATURES, FEATURE_SETS


MIN_PER_CLASS = 25


def _positions(view, seed):
    metadata = view.metadata
    rng = np.random.default_rng(seed)
    return {label: rng.permutation(np.flatnonzero(metadata["Label"].eq(label).to_numpy()))
            for label in (0, 1)}


def training_selection(primary, auxiliary, cap, seed):
    source = _positions(primary, seed)
    primary_support = min(map(len, source.values()))

    def take(positions, per_class):
        return np.sort(np.concatenate([positions[label][:per_class] for label in (0, 1)]))

    if primary_support < MIN_PER_CLASS:
        raise ValueError("The primary fitting partition has fewer than 25 eligible rows in a binary class")
    if auxiliary is not None:
        extra = _positions(auxiliary, seed + 1)
        quota = min(primary_support // 2, min(map(len, extra.values())), cap)
        if quota >= MIN_PER_CLASS:
            return {
                "single": [(primary, take(source, 2 * quota))],
                "multi": [(primary, take(source, quota)), (auxiliary, take(extra, quota))],
            }
    return {"single": [(primary, take(source, min(primary_support, 2 * cap)))]}


def fitted_alignment(source_x, unlabeled_target_x):
    columns = [key for key in ALIGNABLE_FEATURES if key in source_x]
    source = np.log1p(source_x[columns])
    target = np.log1p(unlabeled_target_x[columns])
    source_quantiles = source.quantile([0.25, 0.50, 0.75])
    target_quantiles = target.quantile([0.25, 0.50, 0.75])
    source_iqr = source_quantiles.loc[0.75] - source_quantiles.loc[0.25]
    target_iqr = target_quantiles.loc[0.75] - target_quantiles.loc[0.25]
    used = source_iqr.index[source_iqr.gt(1e-9) & target_iqr.gt(1e-9)]
    return {
        "columns": used.tolist(), "shift_source": source_quantiles.loc[0.50, used],
        "shift_target": target_quantiles.loc[0.50, used],
        "ratio": source_iqr[used] / target_iqr[used], "source_max": source[used].max(),
    }


def aligned(features, alignment):
    adjusted = features.copy()
    columns = alignment["columns"]
    centered = np.log1p(adjusted[columns]) - alignment["shift_target"]
    shifted = centered * alignment["ratio"] + alignment["shift_source"]
    adjusted[columns] = np.expm1(shifted.clip(lower=0, upper=alignment["source_max"], axis=1))
    return adjusted


def operating_threshold(benign_scores, false_positive_target):
    if len(benign_scores) < 100:
        raise ValueError("At least 100 primary validation benign flows are needed to set a threshold")
    return float(np.quantile(benign_scores, 1 - false_positive_target, method="higher"))


def score_metrics(metadata, scores, threshold, held_out=None):
    truth = metadata["Label"].eq(1).to_numpy()
    positive = scores > threshold
    tp = int((truth & positive).sum())
    fp = int((~truth & positive).sum())
    fn = int((truth & ~positive).sum())
    tn = int((~truth & ~positive).sum())
    result = {
        "rows": len(truth), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "fpr": fp / (fp + tn) if fp + tn else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "precision": tp / (tp + fp) if tp + fp else None,
        "average_precision": float(average_precision_score(truth, scores)) if 0 < truth.sum() < len(truth) else None,
    }
    if held_out is not None:
        novel = metadata["family"].eq(held_out).to_numpy()
        support = int(novel.sum())
        result.update(held_out_attacks=support, held_out_recall=int((positive & novel).sum()) / support if support else None)
    return result


def assess(model, test, columns, threshold, held_out, fit_x, adapt=None):
    scores = model.predict_proba(test.features.loc[:, columns])[:, 1]
    result = {"zero_shot": score_metrics(test.metadata, scores, threshold, held_out)}
    if adapt is not None:
        alignment = fitted_alignment(fit_x, adapt.features.loc[:, columns])
        shifted = aligned(test.features.loc[:, columns], alignment)
        result["unlabeled_adaptation"] = {
            "adaptation_rows": len(adapt.features), "aligned_features": alignment["columns"],
            **score_metrics(test.metadata, model.predict_proba(shifted)[:, 1], threshold, held_out),
        }
    return result


def run_comparison(loaded, config, names):
    primary = next(data for data in loaded.values() if data.audit["role"] == "primary")
    auxiliary = next((data.partitions["train"] for data in loaded.values() if data.audit["role"] == "auxiliary"), None)
    source = primary.partitions["train"]
    validation = primary.partitions["validation"]
    held_out = config["held_out_family"]
    window = config["behavior_seconds"] * 1000
    protocols = {
        "all": (None, source, auxiliary, validation),
        "held_out": (held_out, exclude_family(source, held_out, window),
                     exclude_family(auxiliary, held_out, window) if auxiliary is not None else None,
                     exclude_family(validation, held_out, window)),
    }
    options = {}
    for name in names:
        columns = FEATURE_SETS[name]
        for protocol, (held_out, fit_source, fit_auxiliary, val) in protocols.items():
            selected = training_selection(fit_source, fit_auxiliary,
                                          config["max_training_rows_per_class_per_domain"], config["seed"])
            outcome = {
                "feature_set": name, "features": columns, "excluded_family": held_out,
                "multi_available": "multi" in selected, "regimes": {},
            }
            if "multi" not in selected:
                outcome["multi_status"] = ("No auxiliary file" if auxiliary is None
                                           else "Fewer than 25 eligible rows per class and domain for matched training")
            for regime, parts in selected.items():
                x = pd.concat([view.features.iloc[indices].loc[:, columns] for view, indices in parts], ignore_index=True)
                metadata = pd.concat([view.metadata.iloc[indices] for view, indices in parts], ignore_index=True)
                model = RandomForestClassifier(n_estimators=200, max_depth=20, n_jobs=4, random_state=config["seed"])
                started = perf_counter()
                model.fit(x, metadata["Label"])
                fit_seconds = perf_counter() - started
                validation_scores = model.predict_proba(val.features.loc[:, columns])[:, 1]
                threshold = operating_threshold(validation_scores[val.metadata["Label"].eq(0).to_numpy()],
                                                config["target_validation_fpr"])
                training_counts = {
                    key: {"benign": int(group["Label"].eq(0).sum()), "attack": int(group["Label"].eq(1).sum())}
                    for key, group in metadata.groupby("domain", sort=True)
                }
                outcome["regimes"][regime] = {
                    "training": training_counts, "fit_seconds": fit_seconds, "threshold": threshold,
                    "validation": score_metrics(val.metadata, validation_scores, threshold),
                    "evaluations": {
                        key: {"role": data.audit["role"],
                              **assess(model, data.partitions["test"], columns, threshold, held_out, x,
                                       data.partitions.get("adapt"))}
                        for key, data in loaded.items()
                    },
                }
                print(f"{name}/{protocol}/{regime}: {len(x):,} fitting rows", flush=True)
            options[f"{name}/{protocol}"] = outcome
    return options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--input-root", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--fetch-missing", action="store_true", help="Download and release each missing domain in turn")
    parser.add_argument("--output", type=Path, default=Path("runtime/netflow-v3-pilot.json"))
    parser.add_argument("--features", nargs="+", choices=FEATURE_SETS, default=list(FEATURE_SETS))
    args = parser.parse_args()
    config = load_config(args.config)
    start = perf_counter()
    loaded = load_domains(config, args.input_root, args.fetch_missing)
    audit = audit_domains(loaded)
    preparation_seconds = perf_counter() - start
    comparisons = run_comparison(loaded, config, list(dict.fromkeys(args.features)))
    evidence = {
        "benchmark": "University of Queensland NetFlow v3",
        "config_sha256": hashlib.sha256(args.config.read_bytes()).hexdigest(),
        "config": config,
        "model": {"estimator": "RandomForestClassifier", "trees": 200, "max_depth": 20, "jobs": 4},
        "software": {"python": platform.python_version(), "scikit_learn": sklearn.__version__, "pandas": pd.__version__,
                     "numpy": np.__version__, "platform": platform.system(), "logical_cpus": os.cpu_count()},
        "preparation_seconds": preparation_seconds,
        "run_seconds": perf_counter() - start,
        "domains": audit, "comparisons": comparisons,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote measured results to {args.output}", flush=True)


if __name__ == "__main__":
    main()
