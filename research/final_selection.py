"""Final architecture selection: fixed grouped folds, nested choices, estimator seeds."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import importlib.metadata
import json
import subprocess
import time

import joblib
import numpy as np
import pandas as pd

from research.optimize import ROOT, BASE, BASE_CACHE, V2, V2_CACHE, digest, read, save, log, development_data
from research.protocol import assert_disjoint, canonical_hash, measure, make_folds
from research.opt_policy import objectives, combine
from research.opt_training import calibrate_if, if_scores, raw_if, nested_roles, columns
from research.final_core import (SEEDS, MODES, CANDIDATES, QUEUE_BUDGETS, SERVICE_SPEC, fit_rf, rf_scores, fit_anomaly,
    select_candidate, scalar_operating_policies, conditional_operating_policies, alerts, queue_cutoff, queue_flags,
    queue_metrics, paired_seed_group_intervals)
from research.final_model import ExperimentalDetector
from research.freeze import freeze_candidate, verify_freeze
from research.v2_policy import matched_frontier
from src.sentinel_experiments import pick_modes, feature_keys

NAME = "final-selection-2026-12-07"
OUT, CACHE = ROOT / "reports" / NAME, ROOT / "data/processed" / NAME
OPT, OPT_CACHE = ROOT / "reports/targeted-opt-2026-12-07", ROOT / "data/processed/targeted-opt-2026-12-07"
DETECTORS = ("rf_original", "rf_retuned", "v1_hybrid", "v2_conditional", "rf_no_timing", "rf_feature_selected")


def preserve(record=False):
    protected = read(OUT / "protected_files.json")
    changed = [p for p, h in protected.items() if not (ROOT/p).is_file() or digest(ROOT/p) != h]
    if changed: raise RuntimeError(f"Prior research/application file changed: {changed}")
    result = {"files_checked": len(protected), "changed": changed, "historical_evaluations": 0, "website_modified": False}
    if record: save(OUT / "preservation.json", result)
    return result


def initialize():
    OUT.mkdir(exist_ok=True); CACHE.mkdir(exist_ok=True)
    if not (OUT / "protected_files.json").exists():
        files = {ROOT/p for p in subprocess.check_output(["git", "ls-files"], cwd=ROOT).decode().splitlines()}
        for folder in (ROOT/"models", ROOT/"reports", ROOT/"data", ROOT/"research", ROOT/"tests"):
            files.update(p for p in folder.rglob("*") if p.is_file() and NAME not in p.parts and "__pycache__" not in p.parts
                         and not p.name.startswith(("final_", "FINAL_", "test_final")))
        save(OUT/"protected_files.json", {str(p.relative_to(ROOT)).replace("\\","/"):digest(p) for p in sorted(files) if p.is_file()})
    preserve()
    baseline = read(BASE/"protocol.json")
    source = [Path(__file__), Path(__file__).with_name("final_core.py"), Path(__file__).with_name("final_model.py")]
    spec = {"id": NAME, "baseline_protocol_fingerprint": baseline["fingerprint"],
        "training_sha256": baseline["data_sha256"]["training"], "split_semantic_sha256": baseline["split_semantic_sha256"],
        "seeds": list(SEEDS), "seed_scope": "Estimator RF/IF seeds only; original five outer and three inner group memberships stay fixed to isolate estimator randomness. These are not independent new split populations.",
        "candidate_grid": CANDIDATES, "outer": "Original fixed five grouped fit/tune/evaluation roles, unchanged",
        "inner": "Original targeted-optimization three grouped fitting/calibration/validation roles inside each outer fit; choose RF features/params only from inner validation at <=3% FPR, cutoffs only inner calibration at 2.5% FPR. Ties lower FPR, fewer features, grid order.",
        "comparators": list(DETECTORS), "rf_no_timing": "RF parameters selected within drop_timing only",
        "rf_feature_selected": "Features AND RF parameters jointly selected inside each fitting role from four registered choices",
        "thresholds": "Low calibration FPR2.5%, Balanced calibration F1, Maximum calibration FPR18%, fixed V2 rate ladders; original RF/V1 unchanged pick_modes",
        "matched": "Interpolation of tuning-frozen policies, expected randomized-mixture diagnostics only; not deployable exact-rate thresholds",
        "queue": {"methods": ["global_if", "service_if", "rf_review"], "normal_budgets": list(QUEUE_BUDGETS), "primary_normal_budget": .005,
            "case_budget": .005, "calibration": "Normal-budget cutoffs use only eligible nonalert normal tuning scores, denominator all tuning normals. Case-budget cutoffs use eligible nonalert tuning scores without attack labels, denominator all tuning flows. Ties never exceed calibration quota.",
            "service_IF": SERVICE_SPEC, "contexts_min_normal_fit": 400, "max_contexts": 8, "min_normal_reference": 100,
            "defaults": "No automatic response. RF review and service IF investigation are optional; final service IF default disabled. Compare IF against RF review at matched normal and case budgets before recommending its use."},
        "architecture_selection": "Among rf_feature_selected, rf_no_timing, rf_retuned and v2_conditional, require Low FPR<=3% in every seed, mean Low recall >= retuned RF, per-family mean recall drop <=2pp for support>=100. Rank feasible by mean Low recall then mean FPR then RF feature-selected/no-timing/retuned/V2 complexity. If none feasible freeze retuned RF as a failed-research fallback.",
        "uncertainty": "200 paired group-and-estimator-seed bootstrap replicates of fixed OOF predictions; groups resampled jointly across seeds, not 3N independent records. Report all fold/seed metrics; no full retraining/selection uncertainty or fresh confirmation claim.",
        "projection_sensitivity": "Separate seed42 five-fold protocol using retained31-input groups for ALL candidate/comparator fits, with the same grouped fit/tune/inner methods. Refit all comparators, no canonical score-cache reuse. Do not pool with fixed-fold primary results. This checks reduced-input overlap without changing prior results.",
        "final_fit": "Original final fit86115/tune21625 roles. Joint feature/parameter choice from grouped inner CV within final fit only; thresholds/queues calibrated on final tune only. Freeze before any future independent evaluation. No historical evaluation in this run.",
        "independent_gate": "Inventory local data and primary public sources. No independent validation claim without compatible schema/extraction and independent provenance. Missing features cannot be filled with zero as validation.",
        "sources": {p.name:digest(p) for p in source}}
    spec["recipe_hash"] = canonical_hash(spec)
    if (OUT/"registration.json").exists():
        old = read(OUT/"registration.json")
        if old["recipe_hash"] != spec["recipe_hash"]: raise ValueError("Frozen learning recipe changed; use a new run")
        return old
    spec["registered_utc"] = datetime.now(timezone.utc).isoformat()
    save(OUT/"registration.json", spec)
    save(OUT/"environment.json", {"packages": {p:importlib.metadata.version(p) for p in ("numpy","pandas","scikit-learn","joblib","shap")},
         "git_branch":subprocess.check_output(["git","branch","--show-current"],cwd=ROOT).decode().strip()})
    return spec


def canonical_inner(data, fold):
    if data.get("strict_projection"):
        role=data["plan"]["folds"][fold]
        roles=nested_roles(data["frame"],role["fit"],data["groups"],fold)
        for r in roles: assert_disjoint(data["groups"],r["fit"],r["calibrate"],r["validation"],role["tune"],role["evaluation"])
        return roles
    saved = np.load(OPT_CACHE/f"fold_{fold}/inner_memberships.npz")
    roles = [{k:saved[f"{j}_{k}"] for k in ("fit","calibrate","validation")} for j in range(3)]
    outer = data["plan"]["folds"][fold]
    for r in roles:
        assert_disjoint(data["groups"], r["fit"], r["calibrate"], r["validation"], outer["tune"], outer["evaluation"])
        if set(np.concatenate(list(r.values()))) != set(outer["fit"]): raise ValueError("Inner role changed")
    if sorted(np.concatenate([r["validation"] for r in roles]).tolist()) != sorted(outer["fit"].tolist()): raise ValueError("Incomplete inner coverage")
    return roles


def inner_search(data, seed, folder, roles, spec, canonical_fold=None):
    path = folder/"nested_selection.json"
    if path.exists(): return read(path)
    frame = data["frame"]
    np.savez_compressed(folder/"inner_memberships.npz", **{f"{j}_{k}":v for j,r in enumerate(roles) for k,v in r.items()})
    records = []
    for order, candidate in enumerate(CANDIDATES):
        metrics, origins = [], []
        for j, r in enumerate(roles):
            path_scores = folder/f"inner_{j}_{candidate['id']}.npz"
            if path_scores.exists():
                p = np.load(path_scores)
                if str(p["recipe_hash"]) != spec["recipe_hash"]: raise ValueError("Score cache recipe differs")
                for k,v in r.items(): assert np.array_equal(p[k+"_rows"],v)
                ca, va = p["calibration"], p["validation"]
                origin = "this_run_checkpoint"
            elif seed == 42 and canonical_fold is not None and candidate["subset"] == "all":
                original = OPT_CACHE/f"fold_{canonical_fold}/inner_{j}_{candidate['params']['id']}.npz"
                p = np.load(original)
                for k,v in r.items(): assert np.array_equal(p[k+"_rows"],v)
                ca, va = p["calibration"],p["validation"]
                origin = {"read_only_prior_cache":str(original.relative_to(ROOT)),"sha256":digest(original)}
            else:
                log(f"Seed {seed}, {folder.name}: inner {j+1}/3 {candidate['id']}")
                model = fit_rf(frame.iloc[r["fit"]], candidate, seed)
                ca, va = rf_scores(model,frame.iloc[r["calibrate"]]),rf_scores(model,frame.iloc[r["validation"]])
                origin = "new_fitting_only_fit"
            if not path_scores.exists():
                np.savez_compressed(path_scores, recipe_hash=spec["recipe_hash"], calibration=ca,validation=va,
                                    **{k+"_rows":v for k,v in r.items()})
            p = scalar_operating_policies(frame.iloc[r["calibrate"]].label.to_numpy(),ca,{"low":{"kind":"budget","target":.025}})["low"]
            metrics.append(measure(frame.iloc[r["validation"]].label.to_numpy(),alerts(p,va)))
            origins.append(origin)
        records.append({"candidate":candidate,"order":order,"metric":combine(metrics),"inner_metrics":metrics,"origins":origins})
    chosen, ok = select_candidate(records)
    no_time, no_time_ok = select_candidate(records,True)
    result = {"seed":seed,"records":records,"feature_selected":chosen,"no_timing":no_time,
              "feasible":{"feature_selected":ok,"no_timing":no_time_ok},"selection_scope":"fitting_only"}
    save(path,result)
    log(f"Seed {seed}, {folder.name}: selected {chosen['id']}; fixed-no-timing {no_time['id']}")
    return result


def queue_policies(y, attack, queue_scores, policy):
    immediate = alerts(policy,attack,queue_scores["global_if"])
    result = {}
    for kind, budgets in (("normal",QUEUE_BUDGETS),("cases",(.005,))):
        eligible = ~immediate & (np.asarray(y)==0) if kind == "normal" else ~immediate
        denominator = int((np.asarray(y)==0).sum()) if kind == "normal" else len(y)
        for budget in budgets:
            op = f"{kind}_{budget:g}"
            result[op] = {name:queue_cutoff(values,eligible,denominator,budget) for name,values in queue_scores.items()}
    return result


def outer_fold(data, spec, seed, i):
    outroot,cacheroot=data.get("output_root",OUT),data.get("cache_root",CACHE)
    out, folder = outroot/f"seed_{seed}_fold_{i}.json", cacheroot/f"seed_{seed}"/f"fold_{i}"
    if out.exists(): return read(out)
    folder.mkdir(parents=True,exist_ok=True)
    frame, role = data["frame"],data["plan"]["folds"][i]
    assert_disjoint(data["groups"],role["fit"],role["tune"],role["evaluation"])
    selection = inner_search(data,seed,folder,canonical_inner(data,i),spec,None if data.get("strict_projection") else i)
    fit,tune,evaluation = (frame.iloc[role[k]] for k in ("fit","tune","evaluation"))
    if seed == 42 and not data.get("strict_projection"):
        old = joblib.load(V2_CACHE/f"fold_{i}/base.joblib")
        base = {"pre":old["pre"],"model":old["model"],"columns":list(old["pre"].feature_names_in_),"candidate":CANDIDATES[0]}
        global_if = {"global":{"pre":old["normal_pre"],"model":old["isolation"]},"columns":list(old["normal_pre"].feature_names_in_),"local":{}}
        service = joblib.load(OPT_CACHE/f"fold_{i}/if_service_outer.joblib")
        service_if,reference = service["model"],service["reference"]
    else:
        base_path,if_path = folder/"base.joblib",folder/"anomaly.joblib"
        if base_path.exists(): base = joblib.load(base_path)
        else:
            log(f"Seed {seed}, fold {i+1}: original RF fit")
            base = fit_rf(fit,CANDIDATES[0],seed); joblib.dump(base,base_path,compress=3)
        if if_path.exists():
            saved = joblib.load(if_path); global_if,service_if,reference = saved["global"],saved["service"],saved["reference"]
        else:
            global_if,service_if = fit_anomaly(fit,seed,False),fit_anomaly(fit,seed,True)
            reference = calibrate_if(service_if,tune)
            joblib.dump({"global":global_if,"service":service_if,"reference":reference},if_path,compress=3)
    scores = {"base":(rf_scores(base,tune),rf_scores(base,evaluation)),
              "global_if":(raw_if(global_if["global"],tune,global_if["columns"]),raw_if(global_if["global"],evaluation,global_if["columns"])),
              "service_if":(if_scores(service_if,reference,tune),if_scores(service_if,reference,evaluation))}
    models = {CANDIDATES[0]["id"]:base}
    for name,key in (("rf_no_timing","no_timing"),("rf_feature_selected","feature_selected")):
        candidate = selection[key]; artifact = folder/(candidate["id"]+".joblib")
        if candidate["id"] in models: model = models[candidate["id"]]
        elif artifact.exists(): model = joblib.load(artifact)
        else:
            log(f"Seed {seed}, fold {i+1}: selected outer fit {candidate['id']}")
            model = fit_rf(fit,candidate,seed); joblib.dump(model,artifact,compress=3)
        models[candidate["id"]] = model
        scores[name] = (rf_scores(model,tune),rf_scores(model,evaluation))
    y,yt = tune.label.to_numpy(),evaluation.label.to_numpy()
    ops = objectives(y,scores["base"][0])
    policies = {n:scalar_operating_policies(y,scores["base" if n == "rf_retuned" else n][0],ops)
                for n in ("rf_retuned","rf_no_timing","rf_feature_selected")}
    modes = pick_modes(y,scores["base"][0],scores["global_if"][0])
    for n,kind in (("rf_original","scalar"),("v1_hybrid","or")):
        policies[n] = {m:{"kind":kind,"attack":float(p["attack"]),"anomaly":float(p["anomaly"]),"floor":0.} for m,p in modes.items()}
    policies["v2_conditional"] = conditional_operating_policies(y,scores["base"][0],scores["global_if"][0],ops)
    metrics,flags = {},{}
    for n in DETECTORS:
        metrics[n] = {}
        a = scores[n if n in {"rf_no_timing","rf_feature_selected"} else "base"][1]
        for op,p in policies[n].items():
            f = alerts(p,a,scores["global_if"][1]); metrics[n][op] = measure(yt,f)
            if op in MODES: flags[n+"|"+op] = f
    queues,queue_records,queue_flags_saved = {},[],{}
    for detector in ("rf_retuned","rf_no_timing","rf_feature_selected"):
        a,b = scores["base" if detector == "rf_retuned" else detector]
        queues[detector] = {}
        for mode in MODES:
            qcal = {"rf_review":a,"global_if":scores["global_if"][0],"service_if":scores["service_if"][0]}
            qeval = {"rf_review":b,"global_if":scores["global_if"][1],"service_if":scores["service_if"][1]}
            queues[detector][mode] = queue_policies(y,a,qcal,policies[detector][mode])
            immediate = flags[detector+"|"+mode]
            for op,limits in queues[detector][mode].items():
                local = {method:queue_flags(qeval[method],cutoff,immediate) for method,cutoff in limits.items()}
                local["service_unique_after_review"] = local["service_if"] & ~local["rf_review"]
                local["review_plus_service"] = local["service_if"] | local["rf_review"]
                for method,f in local.items():
                    queue_records.append({"detector":detector,"mode":mode,"operation":op,"method":method,**queue_metrics(yt,f,immediate),
                                          "families":evaluation.loc[f,"attack_cat"].value_counts().to_dict()})
                    if detector == "rf_feature_selected" and mode == "low": queue_flags_saved[op+"|"+method] = f
    if seed == 42 and not data.get("strict_projection"):
        expected = read(V2/f"fold_{i}.json")
        for n,oldn in (("rf_original","rf_original"),("rf_retuned","rf_retuned"),("v1_hybrid","v1_original"),("v2_conditional","conditional")):
            for m in MODES:
                for cell in ("tn","fp","fn","tp"): assert metrics[n][m][cell] == expected["metrics"][oldn][m][cell]
    np.savez_compressed(folder/"outer_scores.npz", rows=role["evaluation"],**{n+"|"+part:v[j] for n,v in scores.items() for j,part in enumerate(("tune","evaluation"))})
    np.savez_compressed(folder/"primary_flags.npz",**flags)
    np.savez_compressed(folder/"queue_flags.npz",**queue_flags_saved)
    save(folder/"policies.json",policies); save(folder/"queue_policies.json",queues)
    result = {"seed":seed,"fold":i,"recipe_hash":spec["recipe_hash"],"selection":selection,"metrics":metrics,"queues":queue_records,
              "roles":{k:len(role[k]) for k in ("fit","tune","evaluation")},"outer_group_overlap":0}
    save(out,result); log(f"Seed {seed}, outer {i+1}/5 complete")
    return result


def pool_queues(records):
    from research.final_core import queue_metrics
    sums = {k:sum(r[k] for r in records) for k in ("flows","attacks_total","normal_total","immediate_misses","nonalert_flows","queued","queue_attacks","queue_normal")}
    q,a,n = sums["queued"],sums["queue_attacks"],sums["queue_normal"]
    p = a/q if q else None; baseline = sums["immediate_misses"]/sums["nonalert_flows"] if sums["nonalert_flows"] else 0.
    return {**sums,"precision":p,"missed_attack_recovery":a/sums["immediate_misses"] if sums["immediate_misses"] else None,
            "normal_queue_rate":n/sums["normal_total"],"cases_per_1000_flows":1000*q/sums["flows"],
            "nonalert_attack_prevalence":baseline,"enrichment_vs_random_nonalerts":p/baseline if p is not None and baseline else None}


def develop(data,spec,jobs):
    outroot,cacheroot=data.get("output_root",OUT),data.get("cache_root",CACHE)
    outroot.mkdir(exist_ok=True); cacheroot.mkdir(exist_ok=True)
    seeds=(42,) if data.get("strict_projection") else SEEDS
    if (outroot/"development.json").exists(): return read(outroot/"development.json")
    tasks = [(seed,i) for seed in seeds for i in range(5)]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        folds = list(pool.map(lambda item:outer_fold(data,spec,*item),tasks))
    result = {"recipe_hash":spec["recipe_hash"],"seeds":{},"historical_test_loaded":False}
    all_flags = {n:[] for n in DETECTORS}
    for seed in seeds:
        subset = [r for r in folds if r["seed"] == seed]
        metrics = {n:{op:combine([f["metrics"][n][op] for f in subset]) for op in subset[0]["metrics"][n]} for n in DETECTORS}
        flags = {n+"|"+m:np.zeros(len(data["frame"]),bool) for n in DETECTORS for m in MODES}
        for i,role in enumerate(data["plan"]["folds"]):
            saved = np.load(cacheroot/f"seed_{seed}/fold_{i}/primary_flags.npz")
            for key in flags: flags[key][role["evaluation"]] = saved[key]
        np.savez_compressed(cacheroot/f"seed_{seed}/primary_flags.npz",**flags)
        from research.v2 import family_performance,metric_csv
        metric_csv(metrics,outroot/f"seed_{seed}_metrics.csv")
        family_performance(data["frame"].label.to_numpy(),data["frame"].attack_cat.to_numpy(dtype=str),{k+"|alert":v for k,v in flags.items()},outroot/f"seed_{seed}_per_family.csv")
        for n in DETECTORS: all_flags[n].append(flags[n+"|low"])
        qrows = []
        for detector in ("rf_retuned","rf_no_timing","rf_feature_selected"):
            for mode in MODES:
                keys = sorted({(r["operation"],r["method"]) for r in subset[0]["queues"] if r["detector"]==detector and r["mode"]==mode})
                for operation,method in keys:
                    records = [r for f in subset for r in f["queues"] if r["detector"]==detector and r["mode"]==mode and r["operation"]==operation and r["method"]==method]
                    qrows.append({"detector":detector,"mode":mode,"operation":operation,"method":method,**pool_queues(records)})
        pd.DataFrame(qrows).to_csv(outroot/f"seed_{seed}_queues.csv",index=False)
        result["seeds"][str(seed)] = {"metrics":metrics,"matched":{n:matched_frontier([{"operation":o,"fpr":m["fpr"],"recall":m["recall"]} for o,m in ops.items()]) for n,ops in metrics.items()},"queues":qrows}
    y = data["frame"].label.to_numpy()
    result["paired_seed_group_delta_95"] = {n:paired_seed_group_intervals(y,all_flags[n],all_flags["rf_retuned"],data["groups"]) for n in ("rf_no_timing","rf_feature_selected","v2_conditional")}
    result["per_family_intervals_95"] = {}
    for n in ("rf_no_timing","rf_feature_selected"):
        result["per_family_intervals_95"][n] = {}
        for family in data["frame"].attack_cat.unique():
            if family == "Normal": continue
            mask = data["frame"].attack_cat.to_numpy()==family
            intervals = paired_seed_group_intervals(y[mask],np.asarray(all_flags[n])[:,mask],np.asarray(all_flags["rf_retuned"])[:,mask],data["groups"][mask])
            result["per_family_intervals_95"][n][family] = {"support":int(mask.sum()),"candidate_recall":intervals["candidate"]["recall"],"recall_delta":intervals["delta"]["recall"]}
    result["folds"] = folds
    result["projection_sensitivity"]=bool(data.get("strict_projection"))
    save(outroot/"development.json",result); preserve()
    return result


def sensitivity_data(data):
    reduced=data["frame"].drop(columns=["dur","rate","sinpkt","dinpkt","sjit","djit","tcprtt","synack","ackdat"])
    folds,assignment,semantic=make_folds(reduced)
    groups=feature_keys(reduced).to_numpy(dtype=np.uint64)
    return {**data,"groups":groups,"plan":{"folds":folds,"assignment":assignment,"semantic":semantic},
            "strict_projection":True,"output_root":OUT/"projection_sensitivity","cache_root":CACHE/"projection_sensitivity"}


def sensitivity(data,spec,jobs):
    result=sensitivity_data(data)
    result["cache_root"].mkdir(exist_ok=True)
    result["output_root"].mkdir(exist_ok=True)
    np.savez_compressed(result["cache_root"]/"memberships.npz",groups=result["groups"],assignment=result["plan"]["assignment"],
        **{f"{i}_{key}":v for i,role in enumerate(result["plan"]["folds"]) for key,v in role.items()})
    save(result["output_root"]/"protocol.json",{"group_features":columns(data["frame"],"drop_timing"),"split_semantic_sha256":result["plan"]["semantic"],
        "purpose":"Separate reduced-input group-independence sensitivity; not pooled with original memberships"})
    return develop(result,spec,jobs)


def choose_architecture(result):
    candidates = ("rf_feature_selected","rf_no_timing","rf_retuned","v2_conditional")
    families = {seed:pd.read_csv(OUT/f"seed_{seed}_per_family.csv") for seed in SEEDS}
    gates = {}
    for n in candidates:
        low = [result["seeds"][str(s)]["metrics"][n]["low"] for s in SEEDS]
        base = [result["seeds"][str(s)]["metrics"]["rf_retuned"]["low"] for s in SEEDS]
        drops = []
        for family in families[42].attack_family.unique():
            if family == "Normal": continue
            deltas,support = [],0
            for s in SEEDS:
                block = families[s]; a = block[(block.candidate==n)&(block.operation=="low")&(block.attack_family==family)].iloc[0]
                b = block[(block.candidate=="rf_retuned")&(block.operation=="low")&(block.attack_family==family)].iloc[0]
                deltas.append(float(a.recall-b.recall)); support=int(a.n)
            if support>=100: drops.append({"family":family,"mean_recall_delta":float(np.mean(deltas)),"support":support})
        eligible = all(m["fpr"]<=.03 for m in low) and np.mean([m["recall"] for m in low])>=np.mean([m["recall"] for m in base])-1e-12 and all(d["mean_recall_delta"]>=-.02 for d in drops)
        gates[n] = {"eligible":bool(eligible),"mean_recall":float(np.mean([m["recall"] for m in low])),"mean_fpr":float(np.mean([m["fpr"] for m in low])),"supported_family_deltas":drops}
    eligible = [n for n in candidates if gates[n]["eligible"]]
    chosen = min(eligible,key=lambda n:(-gates[n]["mean_recall"],gates[n]["mean_fpr"],candidates.index(n))) if eligible else "rf_retuned"
    return chosen,gates


def final_fit(data,spec):
    snapshot = OUT/"candidate_freeze.json"
    if snapshot.exists(): verify_freeze(snapshot); return read(OUT/"final_config.json")
    result = read(OUT/"development.json"); architecture,gates = choose_architecture(result)
    folder = CACHE/"final"; folder.mkdir(exist_ok=True)
    role = data["plan"]["folds"][0]; fitting,tuning = role["outer_pool"],role["evaluation"]
    assert_disjoint(data["groups"],fitting,tuning)
    roles = nested_roles(data["frame"],fitting,data["groups"],0)
    for r in roles: assert_disjoint(data["groups"],r["fit"],r["calibrate"],r["validation"],tuning)
    selection = inner_search(data,42,folder,roles,spec)
    candidate = selection["feature_selected"] if architecture=="rf_feature_selected" else selection["no_timing"] if architecture=="rf_no_timing" else CANDIDATES[0]
    frame,fit,tune = data["frame"],data["frame"].iloc[fitting],data["frame"].iloc[tuning]
    rf = fit_rf(fit,candidate,42)
    global_if,service_if = fit_anomaly(fit,42,False),fit_anomaly(fit,42,True)
    reference = calibrate_if(service_if,tune)
    a = rf_scores(rf,tune); n = raw_if(global_if["global"],tune,global_if["columns"]); si = if_scores(service_if,reference,tune)
    ops = {"low":{"kind":"budget","target":.025},"balanced":{"kind":"f1"},"maximum":{"kind":"budget","target":.18}}
    policies = conditional_operating_policies(tune.label.to_numpy(),a,n,ops) if architecture=="v2_conditional" else scalar_operating_policies(tune.label.to_numpy(),a,ops)
    queue_limits = {m:queue_policies(tune.label.to_numpy(),a,{"rf_review":a,"global_if":n,"service_if":si},p)["normal_0.005"] for m,p in policies.items()}
    config = {"architecture":architecture,"candidate":candidate,"estimator_seed":42,"recipe_hash":spec["recipe_hash"],
        "alert_features":rf["columns"],"excluded_timing_features":[c for c in columns(frame) if c not in rf["columns"]],
        "alert_parameters":rf["model"].get_params(),"modes":policies,"queues":queue_limits,
        "service_IF_features":service_if["columns"],"service_IF_spec":SERVICE_SPEC,"service_IF_contexts":list(reference["local"]),
        "required_features_with_service_IF":sorted(set(rf["columns"])|set(service_if["columns"])),
        "input_stage":"Cleaned UNSW-compatible flow features; missing fields are rejected, not zero-filled",
        "fit_rows":len(fitting),"tune_rows":len(tuning),"selection":selection,"development_gates":gates,
        "defaults":{"mode":"low","review":False,"service_investigation":False,"automatic_response":False},
        "independent_validation":False,"historical_evaluation_this_run":False,
        "readiness":"Artifact/schema tested for controlled offline experimental integration only; no deployment/generalization certification"}
    model = ExperimentalDetector(rf,global_if,service_if,reference,policies,queue_limits,config)
    artifact = folder/"experimental_detector.joblib"; joblib.dump(model,artifact,compress=3)
    reloaded = joblib.load(artifact)
    check = tune.iloc[:128]
    for mode in MODES:
        expected = alerts(policies[mode],a[:128],n[:128])
        actual = reloaded.predict(check,mode,review=True,service_investigation=True)
        assert np.array_equal(actual["alert"],expected)
        assert not (actual["alert"] & (actual["review"]|actual["anomaly_investigation"])).any()
        assert not (actual["review"] & actual["anomaly_investigation"]).any()
    save(OUT/"final_config.json",config)
    save(OUT/"frozen_thresholds.json",{m:{"attack":p["attack"],"anomaly":p["anomaly"],"review":queue_limits[m]["rf_review"],"service_investigation":queue_limits[m]["service_if"]} for m,p in policies.items()})
    save(OUT/"selection_evidence.json",{"selection_scope":"training_only","test_used_for_selection":False,
         "protocol_fingerprint":spec["baseline_protocol_fingerprint"],"architecture":architecture,"development_sha256":digest(OUT/"development.json"),"recipe_hash":spec["recipe_hash"]})
    save(OUT/"artifact_roundtrip.json",{"rows":len(check),"modes":list(MODES),"alert_roundtrip_exact":True,"exclusive_channels":True,"missing_fields_zero_filled":False})
    freeze_candidate(BASE/"protocol.json",OUT/"final_config.json",OUT/"frozen_thresholds.json",OUT/"selection_evidence.json",
        [artifact,OUT/"registration.json",Path(__file__),Path(__file__).with_name("final_core.py"),Path(__file__).with_name("final_model.py")],snapshot)
    preserve(); log(f"Frozen final experimental architecture: {architecture}, {candidate['id']}")
    return config


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase",choices=["register","develop","sensitivity","freeze","report","all"],default="all")
    parser.add_argument("--jobs",choices=[1,2],type=int,default=2)
    args=parser.parse_args(); spec=initialize(); data=development_data(spec)
    if args.phase in {"develop","all"}: develop(data,spec,args.jobs)
    if args.phase in {"sensitivity","all"}: sensitivity(data,spec,args.jobs)
    if args.phase in {"freeze","all"}: final_fit(data,spec)
    if args.phase in {"report","all"}:
        from research.final_reporting import report
        report(data)
    preserve(); log(f"Final-selection phase complete: {args.phase}")


if __name__=="__main__": main()
