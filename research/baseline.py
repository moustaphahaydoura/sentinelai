"""Isolated v1 reproduction and nested grouped evaluation. Never writes deployed artifacts.

Run with the restored research interpreter: python -m research.baseline --phase all
Reports: reports/baseline-v1-2026-12-07; ignored caches/replicas: data/processed/same-name.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata
import json
from pathlib import Path
import platform
import subprocess
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from research.protocol import (DETECTORS, METRICS, MODES, assert_disjoint, canonical_hash,
                               compare_metrics, decisions, grouped_bootstrap, inner_thresholds,
                               make_folds, measure, protocol_spec, score_table)
from src.preprocess import TARGETS, remove_duplicates
from src.sentinel import Engine, ROOT
from src.sentinel_experiments import (FAMILIES, feature_keys, features, fit_bundle,
                                      load_partition, outcomes, partition, predicted)

NAME = "baseline-v1-2026-12-07"
OUT = ROOT / "reports" / NAME
CACHE = ROOT / "data" / "processed" / NAME
SAVED = ROOT / "reports" / "sentinel-v1"
RELEASE = ROOT / "models" / "sentinel-v1"
DATA_SHA256 = {
    "training": "bec7dd5ec88dc2a0ccc7a07879d338395ed7421750f675fd0339e07dfe0648fa",
    "testing": "734fe6642edf758f7c94d7d9149426b49d202fe8e7bf0bef47392489c3c0a559",
}


def log(message):
    print(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {message}", flush=True)


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def initialize():
    if OUT.resolve().parent != (ROOT / "reports").resolve() or not OUT.name.startswith("baseline-"):
        raise ValueError("Unsafe result path")
    if CACHE.resolve().parent != (ROOT / "data/processed").resolve():
        raise ValueError("Unsafe replica/cache path")
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    protected = OUT / "protected_files.json"
    if not protected.exists():
        tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
        save(protected, {name: digest(ROOT / name) for name in tracked if name and (ROOT / name).is_file()})
        save(OUT / "environment.json", {
            "started_utc": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
            "executable": __import__("sys").executable, "platform": platform.platform(),
            "processor": platform.processor(), "logical_cpus": __import__("os").cpu_count(),
            "packages": {p: importlib.metadata.version(p) for p in
                         ("numpy", "pandas", "scipy", "scikit-learn", "shap", "joblib", "xgboost")},
            "requirements_sha256": digest(ROOT / "requirements-lock.txt"),
            "initial_git_status": subprocess.check_output(["git", "status", "--short"], cwd=ROOT).decode(),
            "scope": "Frozen scoring, separately fitted unchanged v1 replicas, grouped evaluation; no deployed model optimization"})
    check_preservation()


def check_preservation():
    changed = [name for name, expected in read(OUT / "protected_files.json").items()
               if not (ROOT / name).is_file() or digest(ROOT / name) != expected]
    if changed:
        raise RuntimeError(f"Protected original files changed: {changed}")
    release_checks = {name: digest(RELEASE / name) == expected
                      for name, expected in read(RELEASE / "manifest.json")["checksums_sha256"].items()}
    if not all(release_checks.values()):
        raise RuntimeError("Original release manifest checksum mismatch")
    save(OUT / "preservation.json", {"checked_utc": datetime.now(timezone.utc).isoformat(),
                                   "files_checked": len(read(OUT / "protected_files.json")),
                                   "changed": changed, "release_checksums_verified": release_checks,
                                   "deployed_models_replaced": False})


def load_data():
    hashes = {part: digest(ROOT / "data/raw" / f"UNSW_NB15_{part}-set.csv") for part in ("training", "testing")}
    for part in hashes:
        if hashes[part] != DATA_SHA256[part]:
            raise ValueError(f"Unexpected dataset: {part}")
    cache = CACHE / "cleaned.joblib"
    if cache.exists():
        data = joblib.load(cache)
        if data["hashes"] == hashes:
            return data
    log("Loading and cleaning the original CSVs")
    train, test = load_partition("training"), load_partition("testing")
    strict_mask = ~feature_keys(test).isin(feature_keys(train))
    original_rows = train.drop_duplicates().index.to_numpy()
    dedup = remove_duplicates(train)
    data = {"train": train, "test": test, "strict": test.loc[strict_mask].copy(),
            "strict_mask": strict_mask.to_numpy(), "dedup": dedup, "original_rows": original_rows, "hashes": hashes}
    joblib.dump(data, cache, compress=3)
    return data


def prepare_protocol(data):
    path = CACHE / "memberships.joblib"
    if path.exists():
        plan = joblib.load(path)
    else:
        log("Freezing five outer folds and disjoint inner fit/tune roles")
        folds, assignment, semantic = make_folds(data["dedup"])
        plan = {"folds": folds, "assignment": assignment, "semantic": semantic, "hashes": data["hashes"]}
        joblib.dump(plan, path, compress=3)
    if plan["hashes"] != data["hashes"]:
        raise ValueError("Split cache belongs to different data")
    spec = protocol_spec(data["hashes"], plan["semantic"])
    spec["protocol_source_sha256"] = digest(Path(__file__).with_name("protocol.py"))
    spec["fingerprint"] = canonical_hash(spec)
    frozen = OUT / "protocol.json"
    if frozen.exists() and read(frozen) != spec:
        raise ValueError("Frozen protocol changed: use a separately named research run")
    save(frozen, spec)
    rows = []
    for number, fold in enumerate(plan["folds"]):
        for role in ("fit", "tune", "evaluation"):
            frame = data["dedup"].iloc[fold[role]]
            rows.append({"fold": number, "role": role, "rows": len(frame),
                         "groups": int(feature_keys(frame).nunique()), "normal": int((frame.label == 0).sum()),
                         "attack": int(frame.label.sum()), "families": frame.attack_cat.value_counts().to_dict()})
    save(OUT / "split_summary.json", rows)
    # Compact stable membership file: positions refer to exact deduplicated row order.
    payload = {"original_training_row": data["original_rows"], "outer_fold": plan["assignment"],
               "cleaned_feature_group": feature_keys(data["dedup"]).to_numpy(dtype=np.uint64)}
    for i, fold in enumerate(plan["folds"]):
        for role in ("fit", "tune", "evaluation"):
            payload[f"fold_{i}_{role}"] = fold[role]
    np.savez_compressed(CACHE / "split_memberships.npz", **payload)
    return plan


def bundle_scores(bundle, frame):
    started = time.perf_counter()
    attack, anomaly = predicted(bundle, frame)
    return attack, anomaly, time.perf_counter() - started


def save_scores(key, frame, attack, anomaly):
    np.savez_compressed(CACHE / f"{key}.npz", original_row=frame.index.to_numpy(),
                        y=frame.label.to_numpy(), family=frame.attack_cat.to_numpy(dtype=str),
                        attack=attack, anomaly=anomaly)


def compare_table(table, reference, prefix):
    rows = []
    for mode in MODES:
        for detector in DETECTORS:
            rows += compare_metrics(table[mode][detector], reference["modes"][mode][detector],
                                    f"{prefix}/{mode}/{detector}")
    return rows


def tables_to_csv(value, path):
    rows = []
    for scope, partitions in value.items():
        for part, modes in partitions.items():
            for mode, detectors in modes.items():
                for detector, record in detectors.items():
                    flat = {"source": scope, "partition": part, "mode": mode, "detector": detector,
                            **{k: v for k, v in record.items() if k not in {"confusion_matrix", "group_bootstrap_95"}}}
                    for key, bounds in record.get("group_bootstrap_95", {}).items():
                        flat[f"{key}_ci95_low"], flat[f"{key}_ci95_high"] = bounds
                    rows.append(flat)
    pd.DataFrame(rows).to_csv(path, index=False)


def reproduce(data, plan):
    done = OUT / "reproduction.json"
    if done.exists():
        log("Using completed reproduction checkpoint")
        return read(done)
    saved = read(SAVED / "evaluation.json")
    dedup, test, strict = data["dedup"], data["test"], data["strict"]
    outer = plan["folds"][0]
    fit, tune = dedup.iloc[outer["outer_pool"]], dedup.iloc[outer["evaluation"]]
    assert (len(fit), len(tune), len(strict)) == (86115, 21625, 73790)
    results, comparisons, fit_times = {}, [], {}
    frozen = joblib.load(RELEASE / "full.joblib")
    for source, bundle in [("frozen_v1", frozen), ("refitted_v1", None)]:
        if bundle is None:
            replica = CACHE / "full_refit.joblib"
            if replica.exists():
                bundle = joblib.load(replica)
            else:
                log("Fitting a separate full-profile v1 replica with unchanged hyperparameters")
                start = time.perf_counter()
                bundle, _, _, rf_time = fit_bundle(fit, tune)
                fit_times["full"] = {"rf_seconds": rf_time, "whole_bundle_seconds": time.perf_counter() - start}
                joblib.dump(bundle, replica, compress=3)
        results[source] = {}
        for part, frame in [("validation", tune), ("official", test), ("strict", strict)]:
            log(f"Scoring {source}: {part} ({len(frame):,} flows)")
            attack, novelty, seconds = bundle_scores(bundle, frame)
            save_scores(f"{source}_{part}", frame, attack, novelty)
            table = score_table(frame.label, attack, novelty, bundle["modes"])
            results[source][part] = table
            comparisons += compare_table(table, saved[part], f"{source}/{part}")
        for mode in MODES:
            for key in ("attack", "anomaly", "review"):
                actual, expected = bundle["modes"][mode][key], saved["thresholds"][mode][key]
                comparisons.append({"location": f"{source}/threshold/{mode}", "metric": key,
                                    "expected": expected, "reproduced": actual, "delta": actual - expected,
                                    "matches": abs(actual - expected) <= 1e-12})
    # Original saved Random Forest used a label-aware dedup/random split, retained as historical context.
    log("Reproducing the original saved Random Forest")
    old_fit, old_val = train_test_split(dedup, test_size=.20, stratify=dedup.attack_cat, random_state=42)
    old_model = joblib.load(ROOT / "models/best_model.joblib")
    old_pre = joblib.load(ROOT / "models/preprocessor.joblib")
    legacy = {}
    for part, frame in [("validation", old_val), ("test", test)]:
        pred = old_model.predict(old_pre.transform(features(frame)))
        legacy[part] = measure(frame.label, pred)
        comparisons += compare_metrics(legacy[part], saved["original"][part]["forest"], f"legacy_frozen/{part}")
    heldout = []
    for family in FAMILIES:
        log(f"Reproducing family-excluded v1 replica: {family}")
        reference = next(item for item in saved["held_out"] if item["family"] == family)
        checkpoint = OUT / f"heldout_{family.lower()}.json"
        if checkpoint.exists():
            record = read(checkpoint)
        else:
            family_keys = feature_keys(data["train"].loc[data["train"].attack_cat == family])
            subset = data["train"].loc[~feature_keys(data["train"]).isin(family_keys)]
            tr, va = partition(remove_duplicates(subset))
            assert family not in set(tr.attack_cat) | set(va.attack_cat)
            path = CACHE / f"heldout_{family.lower()}_refit.joblib"
            if path.exists():
                bundle = joblib.load(path)
            else:
                start = time.perf_counter()
                bundle, _, _, rf_time = fit_bundle(tr, va)
                fit_times[family] = {"rf_seconds": rf_time, "whole_bundle_seconds": time.perf_counter() - start}
                joblib.dump(bundle, path, compress=3)
            evaluation = strict.loc[(strict.label == 0) | (strict.attack_cat == family)]
            attack, novelty, seconds = bundle_scores(bundle, evaluation)
            save_scores(f"heldout_{family.lower()}", evaluation, attack, novelty)
            table = score_table(evaluation.label, attack, novelty, bundle["modes"])["balanced"]
            record = {"family": family, "train_n": len(tr), "validation_n": len(va),
                      "rows_purged": len(data["train"]) - len(subset), "thresholds": bundle["modes"]["balanced"],
                      "rescued": table["hybrid"]["tp"] - table["supervised"]["tp"],
                      "extra_false_alarms": table["hybrid"]["fp"] - table["supervised"]["fp"], "metrics": table}
            save(checkpoint, record)
        for detector in DETECTORS:
            comparisons += compare_metrics(record["metrics"][detector], reference[detector], f"heldout_refit/{family}/{detector}")
        heldout.append(record)
        log(f"Completed {family}: rescued {record['rescued']}, extra false alerts {record['extra_false_alarms']}")
    # The deployed heldout artifact must also reproduce its saved fold, without refitting it.
    bundle = joblib.load(RELEASE / "heldout.joblib")
    family = read(RELEASE / "manifest.json")["heldout_family"]
    frame = strict.loc[(strict.label == 0) | (strict.attack_cat == family)]
    a, n, _ = bundle_scores(bundle, frame)
    heldout_frozen = score_table(frame.label, a, n, bundle["modes"])["balanced"]
    reference = next(item for item in saved["held_out"] if item["family"] == family)
    for detector in DETECTORS:
        comparisons += compare_metrics(heldout_frozen[detector], reference[detector], f"heldout_frozen/{family}/{detector}")
    differences = [row for row in comparisons if not row["matches"]]
    result = {"tables": results, "legacy": legacy, "heldout": heldout, "heldout_frozen": heldout_frozen,
              "fit_times": fit_times, "comparisons": len(comparisons), "discrepancies": differences,
              "note": "Saved validation thresholds were selected on that same validation population; nested CV below corrects this evaluation-role reuse."}
    save(done, result)
    pd.DataFrame(comparisons).to_csv(OUT / "saved_comparisons.csv", index=False)
    tables_to_csv(results, OUT / "reproduction_metrics.csv")
    check_preservation()
    log(f"Reproduction complete: {len(comparisons)} comparisons, {len(differences)} discrepancies")
    return result


def cross_validate(data, plan):
    done = OUT / "cross_validation.json"
    if done.exists():
        return read(done)
    frame = data["dedup"]
    groups = feature_keys(frame).to_numpy()
    attack_oof, anomaly_oof = np.full(len(frame), np.nan), np.full(len(frame), np.nan)
    flags_oof = {m: {d: np.zeros(len(frame), dtype=bool) for d in DETECTORS} for m in MODES}
    folds = []
    for i, role in enumerate(plan["folds"]):
        checkpoint = OUT / f"cv_fold_{i}.json"
        predictions = CACHE / f"cv_fold_{i}.npz"
        if checkpoint.exists() and predictions.exists():
            record, saved_scores = read(checkpoint), np.load(predictions)
            a, n = saved_scores["attack"], saved_scores["anomaly"]
        else:
            log(f"CV fold {i + 1}/5: fitting on {len(role['fit']):,}, tuning on {len(role['tune']):,}, evaluating {len(role['evaluation']):,}")
            assert_disjoint(groups, role["fit"], role["tune"], role["evaluation"])
            fit, tune, evaluation = (frame.iloc[role[k]] for k in ("fit", "tune", "evaluation"))
            start = time.perf_counter()
            bundle, _, _, rf_time = fit_bundle(fit, tune)
            fit_seconds = time.perf_counter() - start
            # Canonical single-thread tree summation for new grouped CV; no hyperparameter search.
            bundle["model"].n_jobs = 1
            ta, tn, _ = bundle_scores(bundle, tune)
            bundle["modes"] = inner_thresholds(frame, role["fit"], role["tune"], role["evaluation"], ta, tn)
            a, n, scoring_seconds = bundle_scores(bundle, evaluation)
            table = score_table(evaluation.label, a, n, bundle["modes"])
            record = {"fold": i, "rows": {k: len(role[k]) for k in ("fit", "tune", "evaluation")},
                      "thresholds": bundle["modes"], "metrics": table, "rf_fit_seconds": rf_time,
                      "bundle_fit_seconds": fit_seconds, "batch_scoring_seconds": scoring_seconds,
                      "batch_ms_per_flow": scoring_seconds * 1000 / len(evaluation), "group_overlap": 0}
            np.savez_compressed(predictions, attack=a, anomaly=n, evaluation_rows=role["evaluation"])
            save(checkpoint, record)
        attack_oof[role["evaluation"]], anomaly_oof[role["evaluation"]] = a, n
        for mode in MODES:
            for detector, flags in decisions(a, n, record["thresholds"][mode]).items():
                flags_oof[mode][detector][role["evaluation"]] = flags
        folds.append(record)
        log(f"CV fold {i + 1}/5 complete: Balanced hybrid F1 {record['metrics']['balanced']['hybrid']['f1']:.5f}")
    assert np.isfinite(attack_oof).all() and np.isfinite(anomaly_oof).all()
    pooled, summaries = {}, {}
    for mode in MODES:
        pooled[mode], summaries[mode] = {}, {}
        for detector in DETECTORS:
            pooled[mode][detector] = measure(frame.label, flags_oof[mode][detector])
            summaries[mode][detector] = {
                key: {"mean": float(np.mean([f["metrics"][mode][detector][key] for f in folds])),
                      "sd": float(np.std([f["metrics"][mode][detector][key] for f in folds], ddof=1))}
                for key in METRICS}
            pooled[mode][detector]["group_bootstrap_95"] = grouped_bootstrap(frame.label.to_numpy(), flags_oof[mode][detector], groups)
    payload = {"attack": attack_oof, "anomaly": anomaly_oof, "fold": plan["assignment"], "y": frame.label.to_numpy()}
    for m in MODES:
        for d in DETECTORS:
            payload[f"{m}_{d}"] = flags_oof[m][d]
    np.savez_compressed(CACHE / "cv_oof.npz", **payload)
    result = {"folds": folds, "pooled": pooled, "fold_summary": summaries,
              "n": len(frame), "evaluations_per_row": 1,
              "scope": "Fixed v1 architecture. All preprocessing and thresholds exclude outer evaluation. Hyperparameter selection not performed.",
              "uncertainty_scope": "200-replicate feature-group bootstrap of fixed OOF predictions; conditional on these trained folds, not full retraining uncertainty."}
    save(done, result)
    tables_to_csv({"nested_grouped_oof": {"development": pooled}}, OUT / "cross_validation_metrics.csv")
    check_preservation()
    return result


def benchmark(data):
    path = OUT / "inference_timing.json"
    if path.exists():
        return read(path)
    log("Measuring current-machine inference without SQLite, browser or network")
    bundle = joblib.load(RELEASE / "full.joblib")
    bundle["model"].n_jobs = 1
    frame = data["strict"]
    bundle_scores(bundle, frame.head(100))
    batch = []
    for _ in range(3):
        _, _, seconds = bundle_scores(bundle, frame)
        batch.append({"seconds": seconds, "ms_per_flow": seconds * 1000 / len(frame)})
    rf, anomaly, combined = [], [], []
    sampled = frame.sample(100, random_state=20261207)
    rows = sampled.to_dict("records")
    limits = bundle["modes"]["balanced"]
    from src.evaluate import rule_baseline
    from src.sentinel_experiments import anomaly_scores
    for row in rows:
        start = time.perf_counter()
        raw = pd.DataFrame([row]).drop(columns=TARGETS).loc[:, bundle["pre"].feature_names_in_]
        tick = time.perf_counter()
        attack = bundle["model"].predict_proba(bundle["pre"].transform(raw))[0, 1]
        rf.append((time.perf_counter() - tick) * 1000)
        tick = time.perf_counter()
        novelty = anomaly_scores(bundle, raw)[0]
        anomaly.append((time.perf_counter() - tick) * 1000)
        _ = bool(attack >= limits["attack"] or novelty >= limits["anomaly"])
        rule_baseline(raw)
        combined.append((time.perf_counter() - start) * 1000)
    stats = lambda values: {"mean_ms": float(np.mean(values)), "p50_ms": float(np.percentile(values, 50)),
                            "p95_ms": float(np.percentile(values, 95))}
    result = {"single_flow_samples": len(rows), "sample_seed": 20261207,
              "sample_original_test_rows": [int(v) for v in sampled.index],
              "single_flow": {"rf_transform_and_model": stats(rf),
               "if_transform_and_model": stats(anomaly), "hybrid_full": stats(combined)},
              "batch_rows": len(frame), "warmed_batch_repeats": batch,
              "batch_median_ms_per_flow": float(np.median([b["ms_per_flow"] for b in batch])),
              "scope": "Same loaded full-profile v1. RF n_jobs=1 like deployed Engine. Hybrid includes one-row DataFrame/schema, both transforms/models, OR decision and TTL rule. Excludes XAI, SQLite, HTTP, capture and rendering. RF/IF segments exclude shared DataFrame construction.",
              "historical_benchmark": read(SAVED / "benchmark.json"),
              "comparison_caution": "Hardware, OS, timing workload and measured scope differ. Timing need not reproduce historical values and is not an optimization gain."}
    save(path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["plan", "reproduce", "cv", "diagnostics", "development-errors", "report", "all"], default="all")
    args = parser.parse_args()
    initialize()
    data = load_data()
    plan = prepare_protocol(data)
    if args.phase in {"reproduce", "all"}:
        reproduce(data, plan)
        benchmark(data)
    if args.phase in {"cv", "all"}:
        cross_validate(data, plan)
    if args.phase in {"diagnostics", "all"}:
        from research.diagnostics import diagnose
        diagnose(data, plan)
    if args.phase in {"development-errors", "all"}:
        from research.diagnostics import development_errors
        development_errors(data, plan)
    if args.phase in {"report", "all"}:
        from research.reporting import report
        report()
    else:
        check_preservation()
    log(f"Phase complete: {args.phase}; output {OUT}")


if __name__ == "__main__":
    main()
