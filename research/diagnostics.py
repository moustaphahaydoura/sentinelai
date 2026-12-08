"""Descriptive error, representation-overlap and distribution diagnostics; no tuning."""
import joblib
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp
import shap

from research.baseline import CACHE, OUT, RELEASE, SAVED, check_preservation, log, read, save
from research.protocol import DETECTORS, MODES, decisions, measure
from src.preprocess import CATEGORICAL, TARGETS
from src.sentinel import aggregate_shap, anomaly_scores
from src.sentinel_experiments import feature_keys, features


def encoded_keys(pre, frame):
    return pd.util.hash_pandas_object(pd.DataFrame(pre.transform(features(frame))), index=False).to_numpy()


def development_errors(data, plan):
    """Training-only outer-fold explanations suitable for v2 development hypotheses."""
    done = OUT / "development_error_features.json"
    if done.exists():
        return read(done)
    from research.protocol import assert_disjoint, inner_thresholds
    from src.sentinel_experiments import fit_bundle, predicted
    log("Reconstructing unchanged CV fold 0 for training-only error explanations")
    frame, roles = data["dedup"], plan["folds"][0]
    assert_disjoint(feature_keys(frame).to_numpy(), roles["fit"], roles["tune"], roles["evaluation"])
    fit, tune, evaluation = (frame.iloc[roles[k]] for k in ("fit", "tune", "evaluation"))
    bundle, _, _, _ = fit_bundle(fit, tune)
    bundle["model"].n_jobs = 1
    ta, tn = predicted(bundle, tune)
    bundle["modes"] = inner_thresholds(frame, roles["fit"], roles["tune"], roles["evaluation"], ta, tn)
    attack, novelty = predicted(bundle, evaluation)
    cached = np.load(CACHE / "cv_fold_0.npz")
    maximum_delta = max(float(np.max(np.abs(attack - cached["attack"]))), float(np.max(np.abs(novelty - cached["anomaly"]))))
    assert maximum_delta < 1e-12, "Reconstructed fold differs from the measured OOF predictions"
    joblib.dump(bundle, CACHE / "cv_fold_0_explanations.joblib", compress=3)
    y = evaluation.label.to_numpy()
    flags = decisions(attack, novelty, bundle["modes"]["balanced"])
    rng = np.random.default_rng(20261307)
    memberships = {}
    for cell, mask in {"FP": (y == 0) & flags["supervised"], "FN": (y == 1) & ~flags["supervised"],
                       "TP": (y == 1) & flags["supervised"], "TN": (y == 0) & ~flags["supervised"]}.items():
        candidates = np.flatnonzero(mask)
        memberships[cell] = np.sort(rng.choice(candidates, min(16 if cell in {"FP", "FN"} else 8, len(candidates)), replace=False))
    positions = np.unique(np.concatenate(list(memberships.values())))
    explainer = shap.TreeExplainer(bundle["model"], feature_perturbation="tree_path_dependent")
    x = bundle["pre"].transform(features(evaluation.iloc[positions]))
    effects, maximum_additivity_error = [], 0.0
    for start in range(0, len(positions), 16):
        for offset, values in enumerate(explainer.shap_values(x[start:start + 16])[:, :, 1]):
            grouped = aggregate_shap(bundle["pre"].get_feature_names_out(), values)
            maximum_additivity_error = max(maximum_additivity_error,
                abs(float(explainer.expected_value[1]) + sum(grouped.values()) - attack[positions[start + offset]]))
            effects.append(grouped)
        log(f"Development TreeSHAP {min(start + 16, len(positions))}/{len(positions)}")
    assert maximum_additivity_error < 1e-6
    effects = pd.DataFrame(effects, index=positions)
    rows = []
    for cell, positions_cell in memberships.items():
        selected = effects.loc[positions_cell]
        for column in selected:
            rows.append({"cell": cell, "feature": column, "n": len(selected),
                         "mean_signed": float(selected[column].mean()), "mean_absolute": float(selected[column].abs().mean())})
    pd.DataFrame(rows).to_csv(OUT / "development_error_shap.csv", index=False)
    normal = fit.loc[fit.label == 0]
    reference = {c: normal[c].mode().iloc[0] if c in CATEGORICAL else normal[c].median() for c in features(normal)}
    sensitivities = []
    for cell, mask in {"FP": (y == 0) & flags["anomaly"], "FN": (y == 1) & ~flags["anomaly"]}.items():
        candidates = np.flatnonzero(mask)
        positions_if = rng.choice(candidates, min(24, len(candidates)), replace=False)
        base = features(evaluation.iloc[positions_if])
        for column in base:
            altered = base.copy()
            altered[column] = reference[column]
            delta = novelty[positions_if] - anomaly_scores(bundle, altered)
            sensitivities.append({"cell": cell, "feature": column, "n": len(positions_if),
                                  "mean_score_reduction_when_referenced": float(delta.mean()),
                                  "mean_absolute_change": float(np.abs(delta).mean())})
    pd.DataFrame(sensitivities).to_csv(OUT / "development_isolation_sensitivity.csv", index=False)
    result = {"scope": "Outer fold 0 errors from official training only. Neither fitting nor threshold selection sees these outer rows. No official/strict test rows used.",
              "selection_warning": "One-fold descriptive samples support hypotheses; validate them across inner CV, not on historical tests.",
              "rows": len(evaluation), "shap_sample_rows": len(positions), "sample_seed": 20261307,
              "maximum_difference_from_cached_oof_scores": maximum_delta,
              "maximum_shap_additivity_error": maximum_additivity_error,
              "sampling": {k: len(v) for k, v in memberships.items()},
              "isolation_method": "Actual -score_samples sensitivity to one-feature normal-fitting references; non-additive and not causal or valid-flow counterfactuals."}
    save(done, result)
    check_preservation()
    return result


def diagnose(data, plan):
    done = OUT / "diagnostics.json"
    if done.exists():
        return read(done)
    log("Auditing duplicates, conflicting labels and encoded representation overlaps")
    train, test, strict, dedup = (data[k] for k in ("train", "test", "strict", "dedup"))
    pool, val = plan["folds"][0]["outer_pool"], plan["folds"][0]["evaluation"]
    fit, validation = dedup.iloc[pool], dedup.iloc[val]
    bundle = joblib.load(RELEASE / "full.joblib")
    train_keys, test_keys = feature_keys(train), feature_keys(test)
    groups = train.groupby(train_keys).agg(rows=("label", "size"), binary_labels=("label", "nunique"), families=("attack_cat", "nunique"))
    from sklearn.model_selection import train_test_split
    old_fit, old_val = train_test_split(dedup, test_size=.2, stratify=dedup.attack_cat, random_state=42)
    encoded_fit = encoded_keys(bundle["pre"], fit)
    leakage = {
        "official_training_rows": len(train), "deduplicated_rows": len(dedup),
        "exact_cleaned_row_duplicates_removed": len(train) - len(dedup),
        "unique_cleaned_input_groups": int(train_keys.nunique()),
        "training_input_duplicate_rows_beyond_first": len(train) - int(train_keys.nunique()),
        "conflicting_binary_groups": int((groups.binary_labels > 1).sum()),
        "rows_in_conflicting_binary_groups": int(groups.loc[groups.binary_labels > 1, "rows"].sum()),
        "conflicting_family_groups": int((groups.families > 1).sum()),
        "test_exact_cleaned_row_duplicates_beyond_first": int(test.duplicated().sum()),
        "test_input_duplicate_rows_beyond_first": len(test) - int(test_keys.nunique()),
        "official_test_rows_with_official_training_feature_peer": int(test_keys.isin(train_keys).sum()),
        "legacy_random_validation_overlap_rows": int(feature_keys(old_val).isin(feature_keys(old_fit)).sum()),
        "v1_grouped_validation_overlap_rows": int(feature_keys(validation).isin(feature_keys(fit)).sum()),
        "strict_test_raw_feature_overlap_rows": int(feature_keys(strict).isin(train_keys).sum()),
        "encoded_validation_rows_with_fitting_peer": int(np.isin(encoded_keys(bundle["pre"], validation), encoded_fit).sum()),
        "encoded_strict_test_rows_with_fitting_peer": int(np.isin(encoded_keys(bundle["pre"], strict), encoded_fit).sum()),
        "targets_or_identifiers_in_model_inputs": sorted(set(bundle["pre"].feature_names_in_) & {"label", "attack_cat", "id", "stcpb", "dtcpb"}),
        "representation_note": "Encoding collisions can remain after rare categories merge; this is representational identity, not proof of label leakage.",
        "unmeasured": ["Near-duplicate sessions", "time/site leakage", "source/extractor artifacts beyond available tables"],
        "missing_identifiers": "Published partitions omit original endpoints and capture times; replay device/time fields are synthetic and cannot fix this."}
    assert leakage["v1_grouped_validation_overlap_rows"] == leakage["strict_test_raw_feature_overlap_rows"] == 0
    populations = {}
    for name, frame in [("raw_train", train), ("dedup_train", dedup), ("fitting", fit),
                        ("validation", validation), ("official_test", test), ("strict_test", strict)]:
        populations[name] = {"rows": len(frame), "normal": int((frame.label == 0).sum()),
                             "attack": int(frame.label.sum()), "attack_prevalence": float(frame.label.mean()),
                             "families": {str(k): int(v) for k, v in frame.attack_cat.value_counts().items()}}
    numeric_shift, categorical_shift = [], []
    numeric = features(fit).select_dtypes("number").columns
    for name, frame in [("validation", validation), ("official_test", test), ("strict_test", strict)]:
        for column in numeric:
            statistic = ks_2samp(fit[column], frame[column], method="asymp").statistic
            numeric_shift.append({"partition": name, "feature": column, "ks_distance": float(statistic),
                                  "fitting_median": float(fit[column].median()), "evaluation_median": float(frame[column].median())})
        for column in CATEGORICAL:
            a, b = fit[column].value_counts(normalize=True), frame[column].value_counts(normalize=True)
            levels = a.index.union(b.index)
            categorical_shift.append({"partition": name, "feature": column,
                                      "total_variation": float((a.reindex(levels, fill_value=0) - b.reindex(levels, fill_value=0)).abs().sum() / 2),
                                      "unseen_rows": int((~frame[column].isin(a.index)).sum())})
    pd.DataFrame(numeric_shift).to_csv(OUT / "numeric_distribution_shift.csv", index=False)
    pd.DataFrame(categorical_shift).to_csv(OUT / "categorical_distribution_shift.csv", index=False)
    save(OUT / "data_audit.json", {"leakage": leakage, "populations": populations,
                                  "numeric_shift_scope": "KS distance is a descriptive effect size; no causal attribution or mass significance claim."})

    log("Analyzing false positives, missed attacks and anomaly-only incremental alerts")
    scores = np.load(CACHE / "frozen_v1_strict.npz")
    assert np.array_equal(scores["original_row"], strict.index)
    attack, novelty, y = scores["attack"], scores["anomaly"], strict.label.to_numpy()
    cohorts, increments, examples = [], [], []
    mode_flags = {}
    for mode in MODES:
        mode_flags[mode] = decisions(attack, novelty, bundle["modes"][mode])
        rf, hybrid = mode_flags[mode]["supervised"], mode_flags[mode]["hybrid"]
        increments.append({"mode": mode, "rescued_attacks": int(((y == 1) & ~rf & hybrid).sum()),
                           "added_false_positives": int(((y == 0) & ~rf & hybrid).sum()),
                           "review_records": int(((attack >= bundle["modes"][mode]["review"]) & ~hybrid).sum())})
        for detector, flags in mode_flags[mode].items():
            table = strict[["proto", "service", "state", "sttl", "dttl", "ct_state_ttl", "attack_cat", "label"]].copy()
            table["flag"] = flags
            for column in ("proto", "service", "state", "sttl", "dttl", "ct_state_ttl", "attack_cat"):
                for value, subgroup in table.groupby(column, observed=True):
                    record = measure(subgroup.label, subgroup.flag)
                    if record["tn"] + record["fp"] == 0:
                        record["fpr"] = None
                    if record["tp"] + record["fn"] == 0:
                        record["recall"] = None
                    cohorts.append({"mode": mode, "detector": detector, "feature": column,
                                    "value": str(value), **{k: v for k, v in record.items() if k != "confusion_matrix"}})
        if mode in {"balanced", "low"}:
            for kind, mask, order in [("RF_false_positive", (y == 0) & rf, -attack),
                                      ("RF_false_negative", (y == 1) & ~rf, attack),
                                      ("anomaly_only_false_positive", (y == 0) & ~rf & hybrid, -novelty)]:
                candidates = np.flatnonzero(mask)
                selected = candidates[np.argsort(order[candidates], kind="stable")[:20]]
                for pos in selected:
                    examples.append({"mode": mode, "error": kind, "original_test_row": int(strict.index[pos]),
                                     "attack_score": float(attack[pos]), "anomaly_score": float(novelty[pos]),
                                     **strict.iloc[pos].to_dict()})
    pd.DataFrame(cohorts).to_csv(OUT / "error_cohorts.csv", index=False)
    pd.DataFrame(examples).to_csv(OUT / "error_examples.csv", index=False)
    save(OUT / "hybrid_incremental_cost.json", increments)

    # Signed TreeSHAP describes the supervised score only. Deterministic, explicitly limited samples.
    log("Computing signed TreeSHAP for fixed error/control samples")
    memberships = {}
    rng = np.random.default_rng(20261207)
    for mode in ("balanced", "low"):
        flags = mode_flags[mode]["supervised"]
        for cell, mask in {"FP": (y == 0) & flags, "FN": (y == 1) & ~flags,
                           "TP": (y == 1) & flags, "TN": (y == 0) & ~flags}.items():
            candidates = np.flatnonzero(mask)
            memberships[f"{mode}_{cell}"] = np.sort(rng.choice(candidates, min(16, len(candidates)), replace=False))
    positions = np.unique(np.concatenate(list(memberships.values())))
    x = bundle["pre"].transform(features(strict.iloc[positions]))
    explainer = shap.TreeExplainer(bundle["model"], feature_perturbation="tree_path_dependent")
    encoded_names = bundle["pre"].get_feature_names_out()
    grouped, maximum_error = [], 0.0
    for start in range(0, len(x), 16):
        values = explainer.shap_values(x[start:start + 16])[:, :, 1]
        for offset, contributions in enumerate(values):
            row = aggregate_shap(encoded_names, contributions)
            pos = positions[start + offset]
            maximum_error = max(maximum_error, abs(float(explainer.expected_value[1]) + sum(row.values()) - attack[pos]))
            grouped.append(row)
        log(f"Error TreeSHAP {min(start + 16, len(x))}/{len(x)}")
    assert maximum_error < 1e-6
    effects = pd.DataFrame(grouped, index=positions)
    attributions = []
    for name, subset in memberships.items():
        selected = effects.loc[subset]
        for column in selected:
            attributions.append({"sample": name, "feature": column, "n": len(selected),
                                 "mean_signed": float(selected[column].mean()),
                                 "mean_absolute": float(selected[column].abs().mean())})
    pd.DataFrame(attributions).to_csv(OUT / "error_shap_features.csv", index=False)
    np.savez_compressed(CACHE / "error_shap.npz", original_test_row=strict.index.to_numpy()[positions],
                        features=effects.columns.to_numpy(dtype=str), effects=effects.to_numpy())

    log("Measuring actual Isolation Forest score sensitivity on wrong predictions")
    # Normal-fitting medians/modes; these are reference substitutions, not additive or causal explanations.
    normal = fit.loc[fit.label == 0]
    reference = {column: (normal[column].mode().iloc[0] if column in CATEGORICAL else normal[column].median())
                 for column in features(normal)}
    sensitivity = []
    flags = mode_flags["balanced"]["anomaly"]
    for cell, mask in {"FP": (y == 0) & flags, "FN": (y == 1) & ~flags}.items():
        candidates = np.flatnonzero(mask)
        positions_if = np.sort(rng.choice(candidates, min(24, len(candidates)), replace=False))
        base_frame = features(strict.iloc[positions_if]).copy()
        original = novelty[positions_if]
        for column in base_frame:
            altered = base_frame.copy()
            altered[column] = reference[column]
            effects_if = original - anomaly_scores(bundle, altered)
            sensitivity.append({"cell": cell, "feature": column, "n": len(positions_if),
                                "mean_score_reduction_when_referenced": float(effects_if.mean()),
                                "mean_absolute_change": float(np.abs(effects_if).mean())})
    pd.DataFrame(sensitivity).to_csv(OUT / "isolation_error_sensitivity.csv", index=False)

    frozen, refitted = np.load(CACHE / "frozen_v1_official.npz"), np.load(CACHE / "refitted_v1_official.npz")
    score_deltas = {key: float(np.max(np.abs(frozen[key] - refitted[key]))) for key in ("attack", "anomaly")}
    result = {"leakage": leakage, "populations": populations, "incremental_cost": increments,
              "frozen_vs_refit_max_score_delta": score_deltas,
              "shap": {"unique_sample_rows": len(effects), "per_mode_cell_sample_cap": 16,
                       "maximum_additivity_error": maximum_error,
                       "scope": "Unmatched descriptive error/control samples from strict historical benchmark; RF only, not causality or IF explanation."},
              "isolation_sensitivity": {"samples_per_error_cell_cap": 24,
                  "scope": "Actual -score_samples changes after one-feature normal-fitting median/mode substitution. Not additive SHAP or valid-flow counterfactuals; derived features can become inconsistent."},
              "test_exposure": "These test diagnostics are historical exploratory analyses. They cannot create a newly untouched final evaluation population.",
              "largest_numeric_shift": sorted([row for row in numeric_shift if row["partition"] == "strict_test"],
                                               key=lambda row: row["ks_distance"], reverse=True)[:10]}
    save(done, result)
    check_preservation()
    log("Diagnostics complete")
    return result
