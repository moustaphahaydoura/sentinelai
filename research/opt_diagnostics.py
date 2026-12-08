"""Descriptive development error slices, TTL stress tests, explanations and timing."""
import time
import joblib
import numpy as np
import pandas as pd

from research.optimize import ROOT, OUT, CACHE, V2_CACHE, MODES, read, save, log
from research.opt_training import GROUPS, supervised_scores, if_scores
from research.opt_policy import policy_flags
from research.protocol import measure


def error_profiles(data):
    frame, plan = data["frame"], data["plan"]
    old = np.load(V2_CACHE / "development_primary_flags.npz")
    decisions = {"rf_base": old["rf_retuned|low|alert"]}
    if (CACHE / "primary_flags.npz").exists():
        p = np.load(CACHE / "primary_flags.npz")
        decisions.update({n: p[n + "|low"] for n in ("rf_optimized", "xgb_optimized", "rf_drop_ttl", "rf_if_opt_cond")})
    scores = np.zeros(len(frame))
    overlap = np.zeros(len(frame), bool)
    slice_values = {key: frame[key].astype(str).to_numpy() for key in ("proto", "service", "state", "sttl", "dttl", "ct_state_ttl")}
    for key in ("dbytes", "spkts", "dur", "rate"):
        slice_values[key + "_fit_quartile"] = np.full(len(frame), "", dtype=object)
    for i, role in enumerate(plan["folds"]):
        fit, evaluation = frame.iloc[role["fit"]], frame.iloc[role["evaluation"]]
        scores[role["evaluation"]] = np.load(V2_CACHE / f"fold_{i}/predictions.npz")["attack"]
        for key in ("dbytes", "spkts", "dur", "rate"):
            bins = np.unique(np.r_[-np.inf, fit[key].quantile([.25, .5, .75]).to_numpy(), np.inf])
            slice_values[key + "_fit_quartile"][role["evaluation"]] = pd.cut(evaluation[key], bins, include_lowest=True).astype(str).to_numpy()
        keys = GROUPS["ttl"] + GROUPS["categorical"]
        rates = fit.groupby(keys, dropna=False).label.agg(["size", "mean"]).reset_index()
        merged = evaluation[keys].merge(rates, on=keys, how="left")
        overlap[role["evaluation"]] = ((merged["size"] >= 20) & (merged["mean"] <= .2)).to_numpy()
    slices, numeric, ambiguity = [], [], []
    normal, fuzz = (frame.label.to_numpy() == 0), (frame.attack_cat.to_numpy() == "Fuzzers")
    for model, flags in decisions.items():
        for key, values in slice_values.items():
            tmp = pd.DataFrame({"value": values, "fp": normal & flags, "normal": normal, "fuzzer": fuzz,
                                "fuzzer_miss": fuzz & ~flags, "other_miss": ~normal & ~fuzz & ~flags})
            group = tmp.groupby("value", dropna=False).sum(numeric_only=True)
            for value, row in group.iterrows():
                slices.append({"model": model, "feature": key, "value": value,
                    **{k: int(row[k]) for k in group.columns},
                    "normal_fpr": float(row.fp / row.normal) if row.normal else None,
                    "fuzzer_recall": float(1-row.fuzzer_miss/row.fuzzer) if row.fuzzer else None})
        for cell, mask in {"Fuzzer_FN": fuzz & ~flags, "Fuzzer_TP": fuzz & flags, "Normal_FP": normal & flags, "Normal_TN": normal & ~flags}.items():
            ambiguity.append({"model": model, "cell": cell, "n": int(mask.sum()),
                              "normal_dominated_TTL_context_rows": int((mask & overlap).sum()),
                              "normal_dominated_fraction": float(overlap[mask].mean()) if mask.any() else None})
            for feature in sum(GROUPS.values(), []):
                if feature in GROUPS["categorical"]: continue
                values = frame.loc[mask, feature]
                numeric.append({"model": model, "cell": cell, "feature": feature, "n": len(values),
                    "q25": float(values.quantile(.25)), "median": float(values.median()), "q75": float(values.quantile(.75))})
    pd.DataFrame(slices).to_csv(OUT / "error_feature_slices.csv", index=False)
    pd.DataFrame(numeric).to_csv(OUT / "error_feature_distributions.csv", index=False)
    pd.DataFrame(ambiguity).to_csv(OUT / "ttl_context_ambiguity.csv", index=False)
    groups = data["groups"]
    normal_groups = set(groups[normal])
    result = {"baseline_low": measure(frame.label.to_numpy(), decisions["rf_base"]),
              "fuzzer_support": int(fuzz.sum()), "baseline_fuzzer_missed": int((fuzz & ~decisions["rf_base"]).sum()),
              "fuzzer_rows_sharing_all40_inputs_with_normal": int(np.isin(groups[fuzz], list(normal_groups)).sum()),
              "ambiguity": ambiguity, "scope": "Development OOF only. Quartiles and TTL/context normal-majority references use only the corresponding outer fitting rows. Context overlap is descriptive, not label leakage or proof that all features are identical."}
    save(OUT / "error_profiles.json", result)
    return result


def permutation(data):
    if (OUT / "group_permutation.csv").exists(): return
    rows, mdi = [], []
    frame = data["frame"]
    feature_to_group = {c: group for group, features in GROUPS.items() for c in features}
    from src.sentinel import source_feature
    for i, role in enumerate(data["plan"]["folds"]):
        model = joblib.load(V2_CACHE / f"fold_{i}/base.joblib")
        model = {"pre": model["pre"], "model": model["model"], "columns": list(model["pre"].feature_names_in_)}
        evaluation = frame.iloc[role["evaluation"]]
        cutoff = read(V2_CACHE / f"fold_{i}/policies.json")["rf_retuned"]["low"]["attack"]
        original = np.load(V2_CACHE / f"fold_{i}/predictions.npz")["attack"] >= cutoff
        y, fuzz = evaluation.label.to_numpy(), (evaluation.attack_cat.to_numpy() == "Fuzzers")
        base = measure(y, original)
        totals = {g: 0. for g in GROUPS}
        for feature, value in zip(model["pre"].get_feature_names_out(), model["model"].feature_importances_, strict=True):
            totals[feature_to_group[source_feature(feature)]] += float(value)
        mdi.extend({"fold": i, "group": g, "impurity_importance": value} for g, value in totals.items())
        for group, features in GROUPS.items():
            log(f"Development group permutation: fold {i+1}, {group}")
            changed = evaluation.copy()
            shuffled = np.random.default_rng(20261207+i).permutation(len(evaluation))
            changed.loc[:, features] = evaluation.iloc[shuffled][features].to_numpy()
            flags = supervised_scores(model, changed) >= cutoff
            m = measure(y, flags)
            rows.append({"fold": i, "group": group, **{k: v for k, v in m.items() if k != "confusion_matrix"},
                         "delta_fpr": m["fpr"]-base["fpr"], "delta_recall": m["recall"]-base["recall"],
                         "delta_f1": m["f1"]-base["f1"], "fuzzer_recall": float(flags[fuzz].mean()),
                         "delta_fuzzer_recall": float(flags[fuzz].mean()-original[fuzz].mean())})
    pd.DataFrame(rows).to_csv(OUT / "group_permutation.csv", index=False)
    pd.DataFrame(mdi).to_csv(OUT / "group_impurity_importance.csv", index=False)


def explanations(data):
    if (OUT / "error_shap.json").exists(): return
    import shap
    from src.sentinel import source_feature
    role = data["plan"]["folds"][0]
    evaluation = data["frame"].iloc[role["evaluation"]]
    model = joblib.load(V2_CACHE / "fold_0/base.joblib")
    predicted = np.load(V2_CACHE / "fold_0/predictions.npz")["attack"]
    cutoff = read(V2_CACHE / "fold_0/policies.json")["rf_retuned"]["low"]["attack"]
    flags, normal, fuzz = predicted >= cutoff, evaluation.label.to_numpy() == 0, evaluation.attack_cat.to_numpy() == "Fuzzers"
    cells = {"Fuzzer_FN": fuzz & ~flags, "Fuzzer_TP": fuzz & flags, "Normal_FP": normal & flags, "Normal_TN": normal & ~flags}
    rng, records, max_error = np.random.default_rng(20261207), [], 0.
    explainer = shap.TreeExplainer(model["model"], feature_perturbation="tree_path_dependent")
    group_for = {c: group for group, features in GROUPS.items() for c in features}
    for cell, mask in cells.items():
        positions = np.sort(rng.choice(np.flatnonzero(mask), min(10, int(mask.sum())), replace=False))
        x = model["pre"].transform(evaluation.iloc[positions].loc[:, model["pre"].feature_names_in_])
        effects = explainer.shap_values(x)[:, :, 1]
        for pos, effects_row in zip(positions, effects, strict=True):
            totals = {g: 0. for g in GROUPS}
            for name, value in zip(model["pre"].get_feature_names_out(), effects_row, strict=True): totals[group_for[source_feature(name)]] += float(value)
            max_error = max(max_error, abs(float(explainer.expected_value[1]) + sum(totals.values()) - float(predicted[pos])))
            records.extend({"cell": cell, "outer_row": int(role["evaluation"][pos]), "group": g, "shap_contribution": v} for g, v in totals.items())
        log(f"Development SHAP: {cell}, {len(positions)} sampled rows")
    assert max_error < 1e-6
    pd.DataFrame(records).to_csv(OUT / "error_group_shap.csv", index=False)
    save(OUT / "error_shap.json", {"rows": len(records)//len(GROUPS), "max_additivity_error": max_error,
        "scope": "10 seeded outer-fold0 samples per error/control cell, unchanged RF. Signed group sums explain this model score, not causal attack evidence or a population estimate."})


def diagnostics(data):
    error_profiles(data)
    permutation(data)
    explanations(data)
    complementarity(data)
    generalization_gap(data)
    inner_family_search(data)
    ablation_peer_strata(data)


def ablation_peer_strata(data):
    if not (OUT / "development.json").exists(): return
    from research.opt_training import columns
    frame, records = data["frame"], []
    for i, role in enumerate(data["plan"]["folds"]):
        fit, evaluation = frame.iloc[role["fit"]], frame.iloc[role["evaluation"]]
        flags = np.load(CACHE / f"fold_{i}/primary_flags.npz")
        for subset in ("drop_ttl", "drop_timing", "ttl_only"):
            selected = columns(frame, subset)
            peer = pd.util.hash_pandas_object(evaluation[selected], index=False).isin(pd.util.hash_pandas_object(fit[selected], index=False)).to_numpy()
            for has_peer in (False, True):
                mask = peer == has_peer
                for model in ("rf_base", "rf_" + subset):
                    y, p = evaluation.label.to_numpy()[mask], flags[model + "|low"][mask]
                    fuzz = evaluation.attack_cat.to_numpy()[mask] == "Fuzzers"
                    m = measure(y, p)
                    records.append({"fold": i, "ablation": subset, "has_reduced_input_peer": has_peer, "candidate": model,
                        **{k: v for k, v in m.items() if k != "confusion_matrix"},
                        "fuzzer_support": int(fuzz.sum()), "fuzzer_detected": int(p[fuzz].sum())})
    pd.DataFrame(records).to_csv(OUT / "ablation_peer_strata.csv", index=False)


def inner_family_search(data):
    if not (OUT / "development.json").exists(): return
    from research.opt_policy import scalar_policies
    rows = []
    frame = data["frame"]
    for i in range(5):
        folder = CACHE / f"fold_{i}"
        search, membership = read(folder / "search.json"), np.load(folder / "inner_memberships.npz")
        for record in search["supervised_search"]:
            for j in range(3):
                cal, val = membership[f"{j}_calibrate"], membership[f"{j}_validation"]
                scores = np.load(folder / f"inner_{j}_{record['spec']['id']}.npz")
                p = scalar_policies(frame.iloc[cal].label.to_numpy(), scores["calibration"], {"low": {"kind": "budget", "target": .025}})["low"]
                flags = scores["validation"] >= p["attack"]
                for family in frame.attack_cat.unique():
                    mask = frame.iloc[val].attack_cat.to_numpy() == family
                    rows.append({"outer_fold": i, "inner_fold": j, "candidate": record["spec"]["id"], "family": family,
                                 "support": int(mask.sum()), "alerted": int(flags[mask].sum()),
                                 "scope": "Inner validation only; repeated across outer fitting roles, not independent evaluation"})
    pd.DataFrame(rows).to_csv(OUT / "inner_search_per_family.csv", index=False)


def generalization_gap(data):
    if not (OUT / "development.json").exists(): return
    rows = []
    frame = data["frame"]
    for i, role in enumerate(data["plan"]["folds"]):
        original = joblib.load(V2_CACHE / f"fold_{i}/base.joblib")
        models = {"rf_base": {"pre": original["pre"], "model": original["model"], "columns": list(original["pre"].feature_names_in_)}}
        models.update({name: joblib.load(CACHE / f"fold_{i}/{name}.joblib") for name in ("rf_optimized", "xgb_optimized")})
        policies = read(CACHE / f"fold_{i}/policies.json")
        for name, model in models.items():
            for part in ("fit", "tune", "evaluation"):
                values = frame.iloc[role[part]]
                scores = supervised_scores(model, values)
                flags = scores >= policies[name]["low"]["attack"]
                m = measure(values.label.to_numpy(), flags)
                rows.append({"fold": i, "candidate": name, "role": part,
                             **{k: v for k, v in m.items() if k != "confusion_matrix"}})
    pd.DataFrame(rows).to_csv(OUT / "generalization_gap.csv", index=False)


def complementarity(data):
    if not (CACHE / "primary_flags.npz").exists(): return
    rows = []
    for i, role in enumerate(data["plan"]["folds"]):
        flags = np.load(CACHE / f"fold_{i}/primary_flags.npz")
        scores = np.load(CACHE / f"fold_{i}/outer_scores.npz")
        rf = flags["rf_optimized|low"]
        y = data["frame"].iloc[role["evaluation"]].label.to_numpy().astype(bool)
        for name in ("rf_if_base_cond", "rf_if_opt_cond", "rf_if_opt_or"):
            other = flags[name + "|low"]
            rows.append({"fold": i, "candidate": name, "channel": "immediate",
                "additional_attacks": int((~rf & other & y).sum()), "lost_attacks": int((rf & ~other & y).sum()),
                "additional_normal": int((~rf & other & ~y).sum()), "suppressed_normal": int((rf & ~other & ~y).sum())})
        for name in ("if_base_retuned", "if_optimized", "if_complement", "if_protocol", "if_service"):
            tuning_normal = data["frame"].iloc[role["tune"]].label.to_numpy() == 0
            cutoff = np.quantile(scores[name + "|tune"][tuning_normal], .995, method="higher")
            queue = ~rf & (scores[name + "|evaluation"] >= cutoff)
            rows.append({"fold": i, "candidate": name, "channel": "investigation_0.5pct_normal_calibration",
                "additional_attacks": int((queue & y).sum()), "lost_attacks": 0,
                "additional_normal": int((queue & ~y).sum()), "suppressed_normal": 0})
    pd.DataFrame(rows).to_csv(OUT / "anomaly_incremental_value.csv", index=False)


def benchmark(data):
    if (OUT / "inference_timing.json").exists():
        benchmark_ablation(data)
        return
    role = data["plan"]["folds"][0]
    rows = data["frame"].iloc[role["evaluation"]].sample(40, random_state=20261207)
    samples = [rows.iloc[[j]] for j in range(len(rows))]
    folder, search = CACHE / "fold_0", read(CACHE / "fold_0/search.json")
    model = joblib.load(V2_CACHE / "fold_0/base.joblib")
    models = {"rf_base": {"pre": model["pre"], "model": model["model"], "columns": list(model["pre"].feature_names_in_)}}
    models.update({n: joblib.load(folder / (n + ".joblib")) for n in ("rf_optimized", "xgb_optimized", "rf_drop_ttl", "rf_ttl_only")})
    anomaly = {n: joblib.load(folder / (search["selected"][key]["id"] + "_outer.joblib")) for n, key in (("if_optimized", "if"), ("if_complement", "if_complement"))}
    anomaly.update({n: joblib.load(folder / (n + "_outer.joblib")) for n in ("if_protocol", "if_service")})
    policies = read(folder / "policies.json")
    def call(name, row):
        if name in models: return supervised_scores(models[name], row)
        if name in anomaly:
            b = anomaly[name]; return if_scores(b["model"], b["reference"], row)
        r = supervised_scores(models["rf_optimized"], row)
        b = anomaly["if_complement"]
        n = if_scores(b["model"], b["reference"], row)
        return policy_flags(policies["rf_if_opt_cond"]["low"], r, n)
    results = {}
    for name in [*models, *anomaly, "rf_if_opt_cond"]:
        for row in samples[:3]: call(name, row)
        times = []
        for row in samples:
            start = time.perf_counter(); call(name, row); times.append(1000*(time.perf_counter()-start))
        results[name] = {"mean_ms": float(np.mean(times)), "p50_ms": float(np.median(times)), "p95_ms": float(np.percentile(times, 95))}
        log(f"Timing {name}: median {results[name]['p50_ms']:.2f} ms")
    save(OUT / "inference_timing.json", {"single_flow": results, "samples": len(samples),
        "scope": "Actual warmed one-row calls on identical fold0 development rows. Includes preprocessing; context IF currently computes global and active local scores. Hybrid includes both models and decision. Excludes SHAP, storage, capture and UI. Sequential single-run timings are descriptive, not a throughput or significance claim."})
    benchmark_ablation(data)


def benchmark_ablation(data):
    path = OUT / "ablation_inference_timing.json"
    if path.exists(): return
    role = data["plan"]["folds"][0]
    rows = data["frame"].iloc[role["evaluation"]].sample(40, random_state=20261207)
    base = joblib.load(V2_CACHE / "fold_0/base.joblib")
    models = {"rf_base": {"pre": base["pre"], "model": base["model"], "columns": list(base["pre"].feature_names_in_)},
              "rf_drop_timing": joblib.load(CACHE / "fold_0/rf_drop_timing.joblib")}
    results = {}
    for name, model in models.items():
        for j in range(3): supervised_scores(model, rows.iloc[[j]])
        times = []
        for j in range(len(rows)):
            row = rows.iloc[[j]]
            start = time.perf_counter(); supervised_scores(model, row); times.append(1000*(time.perf_counter()-start))
        results[name] = {"mean_ms": float(np.mean(times)), "p50_ms": float(np.median(times)), "p95_ms": float(np.percentile(times,95))}
        log(f"Matched ablation timing {name}: median {results[name]['p50_ms']:.2f} ms")
    save(path, {"samples": len(rows), "single_flow": results,
                "scope": "Separate paired timing pass for the timing-feature ablation and baseline RF on the same40 development rows as the main benchmark. Preserves the original timing file. Warmed model/preprocessing calls only; timings are descriptive."})
