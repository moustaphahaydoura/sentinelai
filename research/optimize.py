"""Development-only RF/XGBoost/IF optimization; historical artifacts are only hashed."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata
import json
from pathlib import Path
import platform
import subprocess
import time
import uuid

import joblib
import numpy as np
import pandas as pd

from research.protocol import assert_disjoint, canonical_hash, measure
from research.opt_training import (GROUPS, RF_GRID, XGB_GRID, IF_GRID, ABLATIONS, columns, nested_roles,
    fit_supervised, supervised_scores, fit_if, calibrate_if, if_scores)
from research.opt_policy import objectives, scalar_policies, hybrid_policies, policy_flags, combine, rank_search
from research.v2_policy import matched_frontier
from src.preprocess import remove_duplicates
from src.sentinel_experiments import feature_keys, load_partition

ROOT = Path(__file__).resolve().parents[1]
NAME = "targeted-opt-2026-12-07"
OUT, CACHE = ROOT / "reports" / NAME, ROOT / "data/processed" / NAME
BASE = ROOT / "reports/baseline-v1-2026-12-07"
BASE_CACHE = ROOT / "data/processed/baseline-v1-2026-12-07"
V2 = ROOT / "reports/experimental-v2-2026-12-07"
V2_CACHE = ROOT / "data/processed/experimental-v2-2026-12-07"
MODES = ("low", "balanced", "maximum")
LOW = {"low": {"kind": "budget", "target": .025}}


def log(message): print(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {message}", flush=True)
def read(path): return json.loads(Path(path).read_text(encoding="utf-8"))
def digest(path): return sha256(Path(path).read_bytes()).hexdigest()


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def preserve(record=False):
    protected = read(OUT / "protected_files.json")
    changed = [p for p, expected in protected.items() if not (ROOT / p).is_file() or digest(ROOT / p) != expected]
    if changed: raise RuntimeError(f"Pre-existing artifact changed: {changed}")
    result = {"files_checked": len(protected), "changed": changed, "historical_evaluations_this_run": 0}
    if record: save(OUT / "preservation.json", result)
    return result


def initialize():
    OUT.mkdir(exist_ok=True); CACHE.mkdir(exist_ok=True)
    path = OUT / "protected_files.json"
    if not path.exists():
        files = {ROOT / p for p in subprocess.check_output(["git", "ls-files"], cwd=ROOT).decode().splitlines()}
        for folder in (ROOT / "models", BASE, V2, ROOT / "reports/browser-e2e-2026-12-04", BASE_CACHE, V2_CACHE, ROOT / "data/raw", ROOT / "research", ROOT / "tests"):
            files.update(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                         and not p.name.startswith(("opt", "OPT", "test_opt")))
        save(path, {str(p.relative_to(ROOT)).replace("\\", "/"): digest(p) for p in sorted(files) if p.is_file()})
    preserve()
    baseline = read(BASE / "protocol.json")
    recipe = {"id": NAME, "baseline_protocol_fingerprint": baseline["fingerprint"],
        "split_semantic_sha256": baseline["split_semantic_sha256"], "training_sha256": baseline["data_sha256"]["training"],
        "rf_grid": RF_GRID, "xgb_grid": XGB_GRID, "if_grid": IF_GRID, "feature_groups": GROUPS, "ablations": ABLATIONS,
        "nested_selection": "Three family-stratified grouped CV folds inside each existing outer fitting role, seed20261208. Each inner pool reserves 20% groups for threshold calibration, seed202612080+10*outer+inner. No outer tuning/evaluation rows enter model selection.",
        "selection_rule": "Highest inner validation recall with pooled FPR<=3%; ties lower FPR then grid order. If none feasible, lowest FPR and explicitly report failure.",
        "thresholds": "2.5% calibration FPR for Low; inner F1 for Balanced; 18% for Maximum; registered V2 budget/recall ladder and tuning-reference RF matched points.",
        "if_selection": "Separate fitting-only inner selections for standalone IF recall and conditional complementarity to baseline RF. IF fits only normal training rows. Conditional IF parameter ranking jointly calibrates RF/IF cutoffs inside each inner calibration role, never the validation role.",
        "context_IF": "Normal-training contexts >=400 rows, at most8; normal calibration references >=100, otherwise global fallback. Empirical normal ranks, not attack probabilities. No contamination search: raw score_samples bypasses contamination offset.",
        "ablations": ABLATIONS, "ablation_model": RF_GRID[0], "ablation_grouping": "Retain original 40-feature group memberships; report new reduced-input collisions explicitly.",
        "historical_test_access": "No historical evaluation data enter analytics or tuning. Existing test files/caches are hashed only as opaque bytes for preservation. The previously reported 54.40% historical Fuzzer recall is context only, not a target used for tuning.",
        "xgb_fairness": "Same fit/calibration/validation rows and same V1 encoding as RF, CPU hist, seed42; fixed tree counts, no outer early stopping.",
        "sources": {p.name: digest(p) for p in [Path(__file__), Path(__file__).with_name("opt_training.py"), Path(__file__).with_name("opt_policy.py")]},
        "limitations": "Bounded manual grid, historically exposed/reused development benchmark, no fresh confirmatory claim. Grouping is raw40-feature groups; reduced/encoded collisions persist. No real-network or novel-family claim."}
    recipe["recipe_hash"] = canonical_hash(recipe)
    registration = OUT / "registration.json"
    if registration.exists():
        old = read(registration)
        if old["recipe_hash"] != recipe["recipe_hash"]: raise ValueError("Registered learning recipe changed; use a new versioned experiment")
        recipe = old
    else:
        recipe["registered_utc"] = datetime.now(timezone.utc).isoformat()
        save(registration, recipe)
        save(OUT / "environment.json", {"python": platform.python_version(), "platform": platform.platform(),
            "packages": {p: importlib.metadata.version(p) for p in ("numpy", "pandas", "scikit-learn", "xgboost", "shap", "joblib")},
            "git_branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT).decode().strip()})
    return recipe


def development_data(recipe):
    if digest(ROOT / "data/raw/UNSW_NB15_training-set.csv") != recipe["training_sha256"]: raise ValueError("Training CSV changed")
    raw = load_partition("training")  # Sole dataset-loader call in the entire workflow.
    frame = remove_duplicates(raw)
    plan = joblib.load(BASE_CACHE / "memberships.joblib")
    if plan["semantic"] != recipe["split_semantic_sha256"]: raise ValueError("Fixed split changed")
    assert len(frame) == 107740
    groups = feature_keys(frame).to_numpy(dtype=np.uint64)
    assert set(sum(GROUPS.values(), [])) == set(columns(frame))
    return {"frame": frame, "raw": raw, "groups": groups, "plan": plan}


def fit_checkpoint(frame, role, spec, path, recipe):
    if path.exists():
        p = np.load(path)
        assert str(p["recipe_hash"]) == recipe["recipe_hash"]
        for key in role: assert np.array_equal(p[key + "_rows"], role[key])
        return p["calibration"], p["validation"]
    model = fit_supervised(frame.iloc[role["fit"]], spec)
    a = supervised_scores(model, frame.iloc[role["calibrate"]])
    b = supervised_scores(model, frame.iloc[role["validation"]])
    np.savez_compressed(path, recipe_hash=recipe["recipe_hash"], calibration=a, validation=b,
                        **{key + "_rows": rows for key, rows in role.items()})
    return a, b


def inner_search(i, frame, role, groups, folder, recipe):
    path = folder / "search.json"
    if path.exists(): return read(path)
    inner = nested_roles(frame, role["fit"], groups, i)
    for r in inner: assert_disjoint(groups, r["fit"], r["calibrate"], r["validation"], role["tune"], role["evaluation"])
    np.savez_compressed(folder / "inner_memberships.npz", **{f"{j}_{key}": rows for j, r in enumerate(inner) for key, rows in r.items()})
    supervised, anomaly = [], []
    for order, spec in enumerate(RF_GRID + XGB_GRID):
        records = []
        for j, r in enumerate(inner):
            log(f"outer {i+1}: inner {j+1}/3 {spec['id']}")
            a, b = fit_checkpoint(frame, r, spec, folder / f"inner_{j}_{spec['id']}.npz", recipe)
            p = scalar_policies(frame.iloc[r["calibrate"]].label.to_numpy(), a, LOW)["low"]
            records.append(measure(frame.iloc[r["validation"]].label.to_numpy(), b >= p["attack"]))
        supervised.append({"spec": spec, "order": order, "metric": combine(records), "fold_metrics": records})
    for order, spec in enumerate(IF_GRID):
        records, complements = [], []
        for j, r in enumerate(inner):
            cache = folder / f"inner_{j}_{spec['id']}.npz"
            cal, val = frame.iloc[r["calibrate"]], frame.iloc[r["validation"]]
            if cache.exists():
                z = np.load(cache)
                assert str(z["recipe_hash"]) == recipe["recipe_hash"]
                a, b = z["calibration"], z["validation"]
            else:
                log(f"outer {i+1}: inner {j+1}/3 {spec['id']}")
                model = fit_if(frame.iloc[r["fit"]], spec)
                reference = calibrate_if(model, cal)
                a, b = if_scores(model, reference, cal), if_scores(model, reference, val)
                np.savez_compressed(cache, recipe_hash=recipe["recipe_hash"], calibration=a, validation=b)
            y = cal.label.to_numpy()
            p = scalar_policies(y, a, LOW)["low"]
            records.append(measure(val.label.to_numpy(), b >= p["attack"]))
            rf = np.load(folder / f"inner_{j}_rf_v1.npz")
            p = hybrid_policies(y, rf["calibration"], a, LOW)["low"]
            complements.append(measure(val.label.to_numpy(), policy_flags(p, rf["validation"], b)))
        anomaly.append({"spec": spec, "order": order, "metric": combine(records), "fold_metrics": records,
                        "complement_metric": combine(complements), "complement_fold_metrics": complements})
    rf, rf_ok = rank_search([r for r in supervised if r["spec"]["type"] == "rf"])
    xgb, xgb_ok = rank_search([r for r in supervised if r["spec"]["type"] == "xgb"])
    standalone, if_ok = rank_search(anomaly)
    complementary, comp_ok = rank_search([{**r, "metric": r["complement_metric"]} for r in anomaly])
    result = {"selected": {"rf": rf, "xgb": xgb, "if": standalone, "if_complement": complementary},
              "feasible": {"rf": rf_ok, "xgb": xgb_ok, "if": if_ok, "if_complement": comp_ok},
              "supervised_search": supervised, "if_search": anomaly,
              "scope": "Selection uses only validation predictions from three grouped splits inside outer fitting rows; calibration labels never train estimators. Outer tune/evaluation groups are excluded."}
    save(path, result)
    log(f"outer {i+1}: selected " + str({k: v['id'] for k, v in result['selected'].items()}))
    return result


def outer_fold(i, data, recipe):
    out, folder = OUT / f"fold_{i}.json", CACHE / f"fold_{i}"
    if out.exists(): return read(out)
    folder.mkdir(exist_ok=True)
    start = time.perf_counter()
    frame, role, groups = data["frame"], data["plan"]["folds"][i], data["groups"]
    assert_disjoint(groups, role["fit"], role["tune"], role["evaluation"])
    search = inner_search(i, frame, role, groups, folder, recipe)
    fit, tune, evaluation = (frame.iloc[role[k]] for k in ("fit", "tune", "evaluation"))
    original = joblib.load(V2_CACHE / f"fold_{i}/base.joblib")
    base = {"pre": original["pre"], "model": original["model"], "columns": columns(frame), "spec": RF_GRID[0]}
    scores, models, reduced = {}, {"rf_base": base}, {}
    ref = np.load(V2_CACHE / f"fold_{i}/predictions.npz")
    scores["rf_base"] = (supervised_scores(base, tune), ref["attack"])
    assert np.max(np.abs(supervised_scores(base, evaluation) - ref["attack"])) <= 1e-12
    for name, spec, subset in [("rf_optimized", search["selected"]["rf"], "all"), ("xgb_optimized", search["selected"]["xgb"], "all"),
                              *[("rf_" + a, RF_GRID[0], a) for a in ABLATIONS]]:
        p = folder / (name + ".npz")
        model_file = folder / (name + ".joblib")
        if p.exists():
            z = np.load(p); scores[name] = (z["tuning"], z["evaluation"])
        else:
            log(f"outer {i+1}: final fitting {name}")
            model = base if spec["id"] == "rf_v1" and subset == "all" else fit_supervised(fit, spec, subset)
            scores[name] = (supervised_scores(model, tune), supervised_scores(model, evaluation))
            np.savez_compressed(p, tuning=scores[name][0], evaluation=scores[name][1])
            if i == 0 or name in {"rf_optimized", "xgb_optimized"}: joblib.dump(model, model_file, compress=3)
        if subset != "all":
            selected = columns(frame, subset)
            fit_keys = pd.util.hash_pandas_object(fit[selected], index=False)
            eval_keys = pd.util.hash_pandas_object(evaluation[selected], index=False)
            reduced[name] = {"features": selected, "evaluation_rows_with_reduced_feature_peer_in_fit": int(eval_keys.isin(fit_keys).sum()),
                             "scope": "Fixed original memberships; representation collapse, not preprocessing fitted on evaluation rows."}
    # Reference IF raw scores and independently calibrated optimized normal ranks.
    from research.v2_training import base_scores
    _, tn = base_scores(original, tune)
    scores["if_base_retuned"] = (tn, ref["anomaly"])
    if_specs = {s["id"]: s for s in [search["selected"]["if"], search["selected"]["if_complement"], IF_GRID[-2], IF_GRID[-1]]}
    if_values = {}
    for key, spec in if_specs.items():
        p, artifact = folder / (key + "_outer.npz"), folder / (key + "_outer.joblib")
        if p.exists():
            z = np.load(p); a, b = z["tuning"], z["evaluation"]
        else:
            log(f"outer {i+1}: final normal-only fitting {key}")
            model = fit_if(fit, spec); reference = calibrate_if(model, tune)
            a, b = if_scores(model, reference, tune), if_scores(model, reference, evaluation)
            np.savez_compressed(p, tuning=a, evaluation=b)
            joblib.dump({"model": model, "reference": reference}, artifact, compress=3)
        if_values[key] = (a, b)
    for name, key in (("if_optimized", search["selected"]["if"]["id"]), ("if_complement", search["selected"]["if_complement"]["id"]),
                      ("if_protocol", "if_protocol"), ("if_service", "if_service")):
        scores[name] = if_values[key]
    objectives_ = objectives(tune.label.to_numpy(), scores["rf_base"][0])
    policies = {name: scalar_policies(tune.label.to_numpy(), a, objectives_) for name, (a, b) in scores.items()}
    pairs = {"rf_if_base_cond": ("rf_optimized", "if_base_retuned"),
             "rf_if_opt_cond": ("rf_optimized", "if_complement"), "rf_if_opt_or": ("rf_optimized", "if_complement")}
    for name, (r, n) in pairs.items():
        policies[name] = hybrid_policies(tune.label.to_numpy(), scores[r][0], scores[n][0], objectives_, "joint_or" if name.endswith("_or") else "conditional")
    metrics, primary = {}, {}
    for name, operations in policies.items():
        metrics[name] = {}
        for op, p in operations.items():
            flags = policy_flags(p, scores[pairs[name][0]][1], scores[pairs[name][1]][1]) if name in pairs else policy_flags(p, scores[name][1])
            metrics[name][op] = measure(evaluation.label.to_numpy(), flags)
            if op in MODES: primary[f"{name}|{op}"] = flags
    # Existing V1/V2 references come only from development fold files, never historical caches.
    old = read(V2 / f"fold_{i}.json")
    for name, family in (("v1_hybrid", "v1_original"), ("v2_conditional", "conditional")):
        metrics[name] = {m: old["metrics"][family][m] for m in MODES}
        for m in MODES: primary[f"{name}|{m}"] = ref[f"{family}|{m}|alert"]
    for m in MODES:
        for k in ("tn", "fp", "fn", "tp"):
            assert metrics["rf_base"][m][k] == old["metrics"]["rf_retuned"][m][k]
    np.savez_compressed(folder / "outer_scores.npz", rows=role["evaluation"],
                        **{f"{name}|{kind}": value[j] for name, value in scores.items() for j, kind in enumerate(("tune", "evaluation"))})
    np.savez_compressed(folder / "primary_flags.npz", **primary)
    save(folder / "policies.json", policies)
    result = {"fold": i, "recipe_hash": recipe["recipe_hash"], "search": search, "metrics": metrics,
              "reduced_input_collisions": reduced, "roles": {k: len(role[k]) for k in ("fit", "tune", "evaluation")},
              "elapsed_seconds": time.perf_counter() - start, "outer_group_overlap": 0}
    save(out, result)
    log(f"Outer {i+1}/5 complete")
    return result


def develop(data, recipe, jobs):
    if (OUT / "development.json").exists(): return read(OUT / "development.json")
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        folds = list(pool.map(lambda i: outer_fold(i, data, recipe), range(5)))
    names = list(folds[0]["metrics"])
    metrics = {name: {op: combine([f["metrics"][name][op] for f in folds]) for op in folds[0]["metrics"][name]} for name in names}
    flags = {f"{n}|{m}": np.zeros(len(data["frame"]), bool) for n in names for m in MODES}
    for i, role in enumerate(data["plan"]["folds"]):
        p = np.load(CACHE / f"fold_{i}/primary_flags.npz")
        for key in flags: flags[key][role["evaluation"]] = p[key]
    np.savez_compressed(CACHE / "primary_flags.npz", **flags)
    from research.v2 import family_performance, metric_csv, paired_intervals
    metric_csv(metrics, OUT / "metrics.csv")
    frame = data["frame"]
    family_performance(frame.label.to_numpy(), frame.attack_cat.to_numpy(dtype=str), {key + "|alert": v for key, v in flags.items()}, OUT / "per_family.csv")
    matched = {n: matched_frontier([{"operation": op, "fpr": m["fpr"], "recall": m["recall"]} for op, m in ops.items()]) for n, ops in metrics.items()}
    intervals = {n: paired_intervals(frame.label.to_numpy(), flags[n + "|low"], flags["rf_base|low"], data["groups"]) for n in ("rf_optimized", "xgb_optimized", "rf_if_opt_cond")}
    result = {"recipe_hash": recipe["recipe_hash"], "metrics": metrics, "matched": matched, "paired_delta_vs_rf_base_low_95": intervals,
              "folds": folds, "selection_scope": "development_only", "historical_test_loaded": False}
    save(OUT / "development.json", result)
    preserve()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["register", "develop", "diagnostics", "timing", "report", "all"], default="all")
    parser.add_argument("--jobs", choices=[1, 2], type=int, default=2)
    args = parser.parse_args()
    recipe = initialize(); data = development_data(recipe)
    if args.phase in {"develop", "all"}: develop(data, recipe, args.jobs)
    if args.phase in {"diagnostics", "all"}:
        from research.opt_diagnostics import diagnostics
        diagnostics(data)
    if args.phase in {"timing", "all"}:
        from research.opt_diagnostics import benchmark
        benchmark(data)
    if args.phase in {"report", "all"}:
        from research.opt_reporting import report
        report()
    preserve(); log(f"Targeted optimization phase complete: {args.phase}")


if __name__ == "__main__": main()
