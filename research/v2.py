"""Isolated experimental V2 workflow. No website or deployed model writes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata
import json
from pathlib import Path
import platform
import subprocess
import threading
import time
import uuid

import joblib
import numpy as np
import pandas as pd

from research.freeze import freeze_candidate, record_test_access, verify_freeze
from research.protocol import assert_disjoint, canonical_hash, counts_metrics, grouped_bootstrap, measure
from research.v2_policy import (BUDGETS, FAMILIES, FLOORS, NEW_FAMILIES, NOVEL_QUANTILES,
                                RECALL_TARGETS, all_policies, channel_metrics, matched_frontier, routes)
from research.v2_training import base_scores, crossfit, fit_base, fit_fusion, fusion_scores
from src.preprocess import remove_duplicates
from src.sentinel import ROOT
from src.sentinel_experiments import feature_keys, load_partition, pick_modes

NAME = "experimental-v2-2026-12-07"
OUT = ROOT / "reports" / NAME
CACHE = ROOT / "data/processed" / NAME
BASE_OUT = ROOT / "reports/baseline-v1-2026-12-07"
BASE_CACHE = ROOT / "data/processed/baseline-v1-2026-12-07"
RELEASE = ROOT / "models/sentinel-v1"
MODES = ("maximum", "balanced", "low")


def log(message):
    print(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {message}", flush=True)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def preserve(record=False):
    protected = read(OUT / "protected_files.json")
    changed = [p for p, h in protected.items() if not (ROOT / p).is_file() or digest(ROOT / p) != h]
    if changed:
        raise RuntimeError(f"Pre-existing artifact changed: {changed}")
    result = {"checked_utc": datetime.now(timezone.utc).isoformat(), "files_checked": len(protected), "changed": changed,
              "deployed_models_replaced": False, "website_modified": False}
    if record: save(OUT / "preservation.json", result)
    return result


def initialize():
    if OUT.resolve().parent != (ROOT / "reports").resolve() or not OUT.name.startswith("experimental-v2-"):
        raise ValueError("Unsafe experimental result path")
    if CACHE.resolve().parent != (ROOT / "data/processed").resolve():
        raise ValueError("Unsafe experimental cache path")
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    if not (OUT / "protected_files.json").exists():
        external = ROOT.parents[1] / "work/v2-protected-start.json"
        if external.exists():
            protected = read(external)
        else:
            paths = {ROOT / p for p in read(BASE_OUT / "protected_files.json")}
            for folder in (BASE_OUT, BASE_CACHE, ROOT / "research", ROOT / "tests", ROOT / "data/raw"):
                paths.update(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                             and not p.name.startswith(("v2", "test_v2", "V2")))
            protected = {str(p.relative_to(ROOT)): digest(p) for p in paths}
        save(OUT / "protected_files.json", protected)
    preserve()
    baseline = read(BASE_OUT / "protocol.json")
    policy_file = Path(__file__).with_name("v2_policy.py")
    training_file = Path(__file__).with_name("v2_training.py")
    recipe = {
        "id": "sentinel-v2-fusion-20261207", "baseline_protocol_fingerprint": baseline["fingerprint"],
        "split_semantic_sha256": baseline["split_semantic_sha256"], "data_sha256": baseline["data_sha256"],
        "core_source_sha256": {str(p.relative_to(ROOT)): digest(p) for p in (policy_file, training_file)},
        "families": list(FAMILIES), "base_models": "Unchanged v1 RF200/depth20 and normal-only IF120/max_samples512; seed42",
        "meta_crossfit": {"method": "GroupKFold", "folds": 3, "scope": "Only each outer fitting role; fit both preprocessors anew inside each base cross-fit"},
        "meta_model": {"type": "StandardScaler + LogisticRegression", "C": 1., "max_iter": 2000, "random_state": 42,
                       "features": ["logit(clipped RF score)", "IF novelty", "interaction"], "RF_clip": 1e-6,
                       "calibrated_probability_claim": False},
        "threshold_search": {"RF": "all distinct tuning scores plus boundary/gate constants", "IF_normal_quantiles": NOVEL_QUANTILES,
                             "gate_RF_floors": FLOORS, "IF_off_threshold": 2.0},
        "low_calibration_fpr": .025, "primary_outer_fpr_limit": .03,
        "safety_margin": "0.5 percentage points preregistered before V2 results; applied equally to all retuned candidates",
        "selection": "Highest pooled outer Low recall among feasible new families (FPR<=3%); ties lower FPR, then separate/joint/conditional/learned complexity. Also report strongest RF-only comparator. If none feasible, freeze lowest-FPR exploratory candidate and report primary failure.",
        "matched_budget_ladder": BUDGETS, "matched_recall_ladder": RECALL_TARGETS,
        "matched_comparison": "Inner-reference-calibrated points report actual outer rates. Exact matched-rate diagnostics interpolate frozen-policy frontiers (expected randomized mixtures), not test-tuned thresholds or measured integer confusions.",
        "channels": "Immediate alerts define headline TP/FP/FN. Anomaly investigation and RF/fusion review are disjoint separate queues; their attacks do not erase immediate misses.",
        "historical_gate": "Select architecture on grouped development only, fit final original-v1 fit/tune roles, freeze artifact/config/threshold/core hashes, then evaluate only selected family plus frozen RF/V1 baselines.",
        "integration_research_checks": {"global_recall_drop_limit_vs_RF_retuned": .005, "family_recall_drop_limit": .02, "family_min_support": 100,
                                        "note": "Research recommendation checks, not approved operational safety guarantees."},
        "limitations": "Historically exposed benchmark, raw-feature grouping with known encoded collisions, known-family development, conditional post-selection uncertainty; no real-network or novel-family claim.",
    }
    recipe["recipe_hash"] = canonical_hash(recipe)
    registered = OUT / "registration.json"
    if registered.exists():
        old = read(registered)
        if old["recipe_hash"] != recipe["recipe_hash"]:
            raise ValueError("Preregistered recipe changed; use a separately versioned experiment")
        recipe = old
    else:
        recipe["registered_utc"] = datetime.now(timezone.utc).isoformat()
        save(registered, recipe)
        save(OUT / "environment.json", {"python": platform.python_version(), "platform": platform.platform(),
            "processor": platform.processor(), "packages": {p: importlib.metadata.version(p) for p in ("numpy", "pandas", "scikit-learn", "scipy", "joblib")},
            "git_branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT).decode().strip(),
            "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()})
    return recipe


def load_development(recipe):
    # Deliberately do not load the baseline cleaned cache: it also contains test labels.
    path = ROOT / "data/raw/UNSW_NB15_training-set.csv"
    if digest(path) != recipe["data_sha256"]["training"]:
        raise ValueError("Training CSV changed")
    cache = CACHE / "development.joblib"
    if cache.exists():
        data = joblib.load(cache)
    else:
        raw = load_partition("training")
        data = {"raw": raw, "frame": remove_duplicates(raw), "original_rows": raw.drop_duplicates().index.to_numpy()}
        joblib.dump(data, cache, compress=3)
    plan = joblib.load(BASE_CACHE / "memberships.joblib")
    if plan["semantic"] != recipe["split_semantic_sha256"]:
        raise ValueError("Fixed memberships changed")
    data["plan"] = plan
    data["groups"] = feature_keys(data["frame"]).to_numpy(dtype=np.uint64)
    return data


def evaluate_policies(policies, y, attack, novelty, fusion):
    metrics, flags = {}, {}
    for family, operations in policies.items():
        metrics[family] = {}
        for operation, policy in operations.items():
            channels = routes(policy, attack, novelty, fusion)
            metrics[family][operation] = channel_metrics(y, channels)
            for channel, values in channels.items():
                flags[f"{family}|{operation}|{channel}"] = values
    return metrics, flags


def cv_fold(i, data, recipe):
    out, folder = OUT / f"fold_{i}.json", CACHE / f"fold_{i}"
    if out.exists() and (folder / "predictions.npz").exists():
        return read(out)
    folder.mkdir(exist_ok=True)
    frame, role, groups = data["frame"], data["plan"]["folds"][i], data["groups"]
    assert_disjoint(groups, role["fit"], role["tune"], role["evaluation"])
    fit, tune, evaluation = (frame.iloc[role[k]] for k in ("fit", "tune", "evaluation"))
    log(f"V2 fold {i+1}/5: {len(fit):,} fitting, {len(tune):,} tuning, {len(evaluation):,} evaluation")
    start = time.perf_counter()
    base_path = folder / "base.joblib"
    if base_path.exists():
        base = joblib.load(base_path)
    elif i == 0:
        base = joblib.load(BASE_CACHE / "cv_fold_0_explanations.joblib")
        joblib.dump(base, base_path, compress=3)
    else:
        base = fit_base(fit)
        joblib.dump(base, base_path, compress=3)
    ta, tn = base_scores(base, tune)
    ea, en = base_scores(base, evaluation)
    baseline = np.load(BASE_CACHE / f"cv_fold_{i}.npz")
    maximum_delta = max(float(np.max(np.abs(ea - baseline["attack"]))), float(np.max(np.abs(en - baseline["anomaly"]))))
    if maximum_delta > 1e-12:
        raise ValueError(f"V1 base-model reconstruction differs in fold {i}: {maximum_delta}")
    limits = pick_modes(tune.label.to_numpy(), ta, tn)
    expected = read(BASE_OUT / f"cv_fold_{i}.json")
    for mode in MODES:
        for key in ("attack", "anomaly", "review"):
            if abs(limits[mode][key] - expected["thresholds"][mode][key]) > 1e-12:
                raise ValueError("V1 reference thresholds did not reproduce")
    ca, cn, audit = crossfit(frame, role["fit"], groups, folder / "meta_crossfit", recipe["recipe_hash"],
                              log=lambda message: log(f"fold {i+1}: {message}"))
    fusion = fit_fusion(ca, cn, fit.label.to_numpy())
    joblib.dump(fusion, folder / "fusion.joblib", compress=3)
    tf, ef = fusion_scores(fusion, ta, tn), fusion_scores(fusion, ea, en)
    log(f"V2 fold {i+1}/5: selecting all policies on inner tuning scores")
    policies = all_policies(tune.label.to_numpy(), ta, tn, tf, limits)
    metrics, flags = evaluate_policies(policies, evaluation.label.to_numpy(), ea, en, ef)
    # Paired reference-count regression against the established baseline.
    for family, detector in (("rf_original", "supervised"), ("v1_original", "hybrid")):
        for mode in MODES:
            for key in ("tn", "fp", "fn", "tp"):
                if metrics[family][mode][key] != expected["metrics"][mode][detector][key]:
                    raise ValueError("Reference confusion counts changed")
    np.savez_compressed(folder / "predictions.npz", rows=role["evaluation"], attack=ea, anomaly=en, fusion=ef, **flags)
    save(folder / "policies.json", policies)
    save(folder / "meta_audit.json", audit)
    result = {"fold": i, "recipe_hash": recipe["recipe_hash"], "roles": {k: len(role[k]) for k in ("fit", "tune", "evaluation")},
              "base_max_delta_vs_v1_oof": maximum_delta, "metrics": metrics, "meta_audit": audit,
              "fusion_standardized_coefficients": fusion[-1].coef_[0].tolist(),
              "elapsed_seconds": time.perf_counter() - start, "outer_group_overlap": 0}
    save(out, result)
    log(f"V2 fold {i+1}/5 complete")
    return result


def aggregate(records):
    result = counts_metrics([sum(r[k] for r in records) for k in ("tn", "fp", "fn", "tp")])
    for name in ("investigation", "review"):
        for field in ("flows", "attacks", "normal"):
            key = f"{name}_{field}"
            result[key] = sum(r[key] for r in records)
    result["alert_or_investigation"] = counts_metrics([sum(r["alert_or_investigation"][k] for r in records) for k in ("tn", "fp", "fn", "tp")])
    return result


def metric_csv(tables, destination):
    rows = []
    for family, operations in tables.items():
        for operation, metric in operations.items():
            rows.append({"family": family, "operation": operation,
                         **{k: v for k, v in metric.items() if not isinstance(v, (list, dict))}})
    pd.DataFrame(rows).to_csv(destination, index=False)


def matched_tables(metrics):
    return {family: matched_frontier([{"fpr": m["fpr"], "recall": m["recall"], "operation": op}
                                      for op, m in operations.items()]) for family, operations in metrics.items()}


def family_performance(y, families, primary_flags, destination):
    rows = []
    for key, flags in primary_flags.items():
        if not key.endswith("|alert"):
            continue
        family, operation, _ = key.split("|")
        for attack_family in np.unique(families):
            mask = families == attack_family
            metric = measure(np.asarray(y)[mask], flags[mask])
            rows.append({"candidate": family, "operation": operation, "attack_family": attack_family,
                         **{k: v for k, v in metric.items() if k != "confusion_matrix"},
                         "attack_recall": metric["recall"] if attack_family != "Normal" else None})
    pd.DataFrame(rows).to_csv(destination, index=False)


def paired_intervals(y, a, b, groups, replicates=200):
    _, inverse = np.unique(groups, return_inverse=True)
    ng = int(inverse.max()) + 1
    cells = []
    for flags in (a, b):
        block = np.zeros((ng, 4), dtype=np.int64)
        np.add.at(block, (inverse, np.asarray(y, dtype=int) * 2 + flags.astype(int)), 1)
        cells.append(block)
    rng, samples = np.random.default_rng(20261207), []
    for _ in range(replicates):
        selected = rng.integers(0, ng, ng)
        left, right = [counts_metrics(block[selected].sum(axis=0)) for block in cells]
        samples.append({k: left[k] - right[k] for k in ("recall", "fpr", "f1")})
    return {k: [float(v) for v in np.quantile([s[k] for s in samples], [.025, .975])] for k in samples[0]}


def develop(data, recipe, jobs=2):
    path = OUT / "development.json"
    if path.exists(): return read(path)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        folds = list(pool.map(lambda i: cv_fold(i, data, recipe), range(5)))
    metrics = {family: {op: aggregate([f["metrics"][family][op] for f in folds])
                        for op in folds[0]["metrics"][family]} for family in FAMILIES}
    n = len(data["frame"])
    primary_flags = {f"{family}|{mode}|{channel}": np.zeros(n, dtype=bool)
                     for family in FAMILIES for mode in MODES for channel in ("alert", "investigation", "review")}
    for i in range(5):
        scores = np.load(CACHE / f"fold_{i}/predictions.npz")
        rows = scores["rows"]
        for key in primary_flags: primary_flags[key][rows] = scores[key]
    np.savez_compressed(CACHE / "development_primary_flags.npz", **primary_flags)
    metric_csv(metrics, OUT / "development_metrics.csv")
    family_performance(data["frame"].label.to_numpy(), data["frame"].attack_cat.to_numpy(dtype=str), primary_flags,
                       OUT / "development_per_family.csv")
    complexity = {"rf_original": 0, "rf_retuned": 0, "separate_anomaly": 1, "v1_original": 2,
                  "joint_or": 2, "conditional": 3, "learned_fusion": 4}
    feasible = [family for family in NEW_FAMILIES if metrics[family]["low"]["fpr"] <= .03]
    ranking = sorted(feasible, key=lambda f: (-metrics[f]["low"]["recall"], metrics[f]["low"]["fpr"], complexity[f]))
    if ranking:
        selected = ranking[0]
    else:
        selected = min(NEW_FAMILIES, key=lambda f: (metrics[f]["low"]["fpr"], -metrics[f]["low"]["recall"]))
    overall = [f for f in FAMILIES if metrics[f]["low"]["fpr"] <= .03]
    overall = sorted(overall, key=lambda f: (-metrics[f]["low"]["recall"], metrics[f]["low"]["fpr"], complexity[f]))
    y = data["frame"].label.to_numpy()
    intervals = paired_intervals(y, primary_flags[f"{selected}|low|alert"], primary_flags["rf_retuned|low|alert"], data["groups"])
    result = {"recipe_hash": recipe["recipe_hash"], "folds": folds, "metrics": metrics,
              "selected_v2_family": selected, "primary_feasible": bool(ranking), "feasible_new_ranking": ranking,
              "best_detector_including_RF": overall[0] if overall else None,
              "paired_low_delta_vs_rf_retuned_95": intervals,
              "paired_interval_scope": "Conditional, post-selection group bootstrap of fixed OOF predictions; does not account for candidate-selection or retraining uncertainty.",
              "matched": matched_tables(metrics),
              "selection_scope": "training_only", "test_used_for_selection": False}
    save(path, result)
    save(OUT / "selection_evidence.json", {"selection_scope": "training_only", "test_used_for_selection": False,
         "protocol_fingerprint": read(BASE_OUT / "protocol.json")["fingerprint"], "recipe_hash": recipe["recipe_hash"],
         "selected_family": selected, "primary_feasible": bool(ranking), "development_sha256": digest(path)})
    preserve()
    log(f"Development selected {selected}; strongest detector including RF: {result['best_detector_including_RF']}; feasible={bool(ranking)}")
    return result


def final_fit(data, recipe):
    snapshot = OUT / "selected_freeze.json"
    if snapshot.exists():
        verify_freeze(snapshot)
        return read(OUT / "final_config.json")
    development = read(OUT / "development.json")
    selected = development["selected_v2_family"]
    frame, role = data["frame"], data["plan"]["folds"][0]
    fit_rows, tune_rows = role["outer_pool"], role["evaluation"]
    assert_disjoint(data["groups"], fit_rows, tune_rows)
    folder = CACHE / "final"
    folder.mkdir(exist_ok=True)
    log("Final fitting uses the original-v1 86,115 fit / 21,625 tuning roles; no historical data")
    ca, cn, audit = crossfit(frame, fit_rows, data["groups"], folder / "meta_crossfit", recipe["recipe_hash"],
                              log=lambda message: log("final: " + message))
    fusion = fit_fusion(ca, cn, frame.iloc[fit_rows].label.to_numpy())
    # These are the exact v1 base models trained on this fixed fitting role, already reproduced.
    base = joblib.load(RELEASE / "full.joblib")
    base["model"].n_jobs = 1
    ta, tn = base_scores(base, frame.iloc[tune_rows])
    tf = fusion_scores(fusion, ta, tn)
    limits = pick_modes(frame.iloc[tune_rows].label.to_numpy(), ta, tn)
    policies = all_policies(frame.iloc[tune_rows].label.to_numpy(), ta, tn, tf, limits)
    bundle = {"base": base, "fusion": fusion, "selected_family": selected,
              "recipe_hash": recipe["recipe_hash"], "policies": policies}
    artifact = folder / "selected_bundle.joblib"
    joblib.dump(bundle, artifact, compress=3)
    config = {"selected_family": selected, "recipe_hash": recipe["recipe_hash"], "fit_rows": len(fit_rows), "tune_rows": len(tune_rows),
              "policies": policies, "meta_audit": audit,
              "fusion_coefficients": fusion[-1].coef_[0].tolist(),
              "baseline_base_artifact_sha256": digest(RELEASE / "full.joblib"),
              "history_evaluated_families": list(dict.fromkeys(["rf_original", "v1_original", "rf_retuned", selected])),
              "note": "All policies calibrated using training tuning rows before freeze; only selected V2 and baselines are evaluated historically."}
    save(OUT / "final_config.json", config)
    save(OUT / "selected_thresholds.json", {mode: policies[selected][mode] for mode in MODES})
    freeze_candidate(BASE_OUT / "protocol.json", OUT / "final_config.json", OUT / "selected_thresholds.json",
                     OUT / "selection_evidence.json", [artifact, OUT / "registration.json",
                     Path(__file__), Path(__file__).with_name("v2_policy.py"), Path(__file__).with_name("v2_training.py")], snapshot)
    preserve()
    log(f"Selected candidate frozen: {read(snapshot)['candidate_fingerprint']}")
    return config


def load_historical(recipe):
    # This check occurs before reading the testing CSV or its labels.
    verify_freeze(OUT / "selected_freeze.json")
    record_test_access(OUT / "selected_freeze.json", OUT / "historical_access.jsonl", "Selected frozen V2 and preregistered baselines; no tuning")
    path = ROOT / "data/raw/UNSW_NB15_testing-set.csv"
    if digest(path) != recipe["data_sha256"]["testing"]:
        raise ValueError("Historical CSV changed")
    return load_partition("testing")


def historical(data, recipe):
    path = OUT / "historical.json"
    if path.exists():
        verify_freeze(OUT / "selected_freeze.json")
        return read(path)
    config = read(OUT / "final_config.json")
    test = load_historical(recipe)
    strict = test.loc[~feature_keys(test).isin(feature_keys(data["raw"]))]
    assert (len(test), len(strict)) == (82332, 73790)
    bundle = joblib.load(CACHE / "final/selected_bundle.joblib")
    policies = {family: config["policies"][family] for family in config["history_evaluated_families"]}
    results = {}
    reference = read(BASE_OUT / "reproduction.json")["tables"]["frozen_v1"]
    regressions = []
    for name, frame in (("official", test), ("strict", strict)):
        log(f"Evaluating frozen candidate on historical {name}: {len(frame):,} rows")
        a, n = base_scores(bundle["base"], frame)
        f = fusion_scores(bundle["fusion"], a, n)
        metrics, flags = evaluate_policies(policies, frame.label.to_numpy(), a, n, f)
        for family, detector in (("rf_original", "supervised"), ("v1_original", "hybrid")):
            for mode in MODES:
                for key in ("tn", "fp", "fn", "tp"):
                    regressions.append({"partition": name, "family": family, "mode": mode, "cell": key,
                                        "matches": metrics[family][mode][key] == reference[name][mode][detector][key]})
        metric_csv(metrics, OUT / f"historical_{name}_metrics.csv")
        primary = {key: value for key, value in flags.items() if key.split("|")[1] in MODES}
        family_performance(frame.label.to_numpy(), frame.attack_cat.to_numpy(dtype=str), primary, OUT / f"historical_{name}_per_family.csv")
        np.savez_compressed(CACHE / f"historical_{name}.npz", original_row=frame.index.to_numpy(), attack=a, anomaly=n, fusion=f, **primary)
        results[name] = {"metrics": metrics, "matched": matched_tables(metrics)}
    save(OUT / "baseline_historical_regression.json", regressions)
    result = {"selected_family": config["selected_family"], "results": results,
              "baseline_regression_passed": all(r["matches"] for r in regressions),
              "scope": "Post-freeze historical comparison only. Candidate selection and thresholds were not changed after evaluation."}
    save(path, result)
    preserve()
    return result


def predict_one(bundle, policy, row):
    frame = pd.DataFrame([row])
    base = bundle["base"]
    x = frame.loc[:, base["pre"].feature_names_in_]
    a = base["model"].predict_proba(base["pre"].transform(x))[:, 1]
    n = np.zeros_like(a)
    if policy["family"] not in {"rf_original", "rf_retuned"}:
        n = -base["isolation"].score_samples(base["normal_pre"].transform(x))
    f = fusion_scores(bundle["fusion"], a, n) if policy["family"] == "learned_fusion" else None
    return routes(policy, a, n, f)


def benchmark(data):
    path = OUT / "inference_timing.json"
    if path.exists(): return read(path)
    verify_freeze(OUT / "selected_freeze.json")
    bundle = joblib.load(CACHE / "final/selected_bundle.joblib")
    rows = data["frame"].iloc[data["plan"]["folds"][0]["evaluation"]].sample(60, random_state=20261207)
    samples = rows.drop(columns=["label", "attack_cat"]).to_dict("records")
    results = {}
    for family in FAMILIES:
        policy = bundle["policies"][family]["low"]
        for row in samples[:3]: predict_one(bundle, policy, row)
        times = []
        for row in samples:
            start = time.perf_counter()
            predict_one(bundle, policy, row)
            times.append((time.perf_counter() - start) * 1000)
        results[family] = {"mean_ms": float(np.mean(times)), "p50_ms": float(np.percentile(times, 50)), "p95_ms": float(np.percentile(times, 95))}
        log(f"Timing {family}: median {results[family]['p50_ms']:.2f} ms")
    result = {"single_flow": results, "samples": len(samples), "sample_development_rows": [int(i) for i in rows.index],
              "scope": "Actual warmed one-row experimental-engine calls on identical development-only rows, Low policies. RF-only skips IF; all investigation-capable policies compute IF. Learned fusion includes scaler/logistic overhead. Excludes SHAP, storage, network, capture and UI. Timings are not live throughput."}
    save(path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["register", "develop", "freeze", "historical", "timing", "report", "all"], default="all")
    parser.add_argument("--jobs", type=int, choices=[1, 2], default=2)
    args = parser.parse_args()
    recipe = initialize()
    data = load_development(recipe)
    if args.phase in {"develop", "all"}: develop(data, recipe, args.jobs)
    if args.phase in {"freeze", "all"}: final_fit(data, recipe)
    if args.phase in {"historical", "all"}: historical(data, recipe)
    if args.phase in {"timing", "all"}: benchmark(data)
    if args.phase in {"report", "all"}:
        from research.v2_reporting import report
        report()
    preserve()
    log(f"V2 phase complete: {args.phase}")


if __name__ == "__main__": main()
