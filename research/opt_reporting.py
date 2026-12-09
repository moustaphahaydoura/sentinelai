"""Render actual measured targeted-optimization results; no model selection here."""
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from research.optimize import ROOT, OUT, CACHE, MODES, read, save, digest, preserve

MAIN = ["rf_base", "v1_hybrid", "v2_conditional", "rf_optimized", "xgb_optimized", "rf_if_base_cond", "rf_if_opt_cond", "rf_if_opt_or"]


def pct(x): return "N/A" if x is None or not np.isfinite(x) else f"{100*x:.2f}%"


def table(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"]*len(headers)) + " |"]
        + ["| " + " | ".join(map(str, row)) + " |" for row in rows])


def metric_table(metrics, names, modes=MODES):
    return table(["Mode", "Candidate", "Accuracy", "Precision", "Recall", "F1", "FPR", "TN, FP, FN, TP"],
        [[mode, name, *[pct(metrics[name][mode][k]) for k in ("accuracy", "precision", "recall", "f1", "fpr")],
          ", ".join(f"{metrics[name][mode][k]:,}" for k in ("tn", "fp", "fn", "tp"))] for mode in modes for name in names])


def figures(result, family):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), layout="constrained")
    for name in ("rf_base", "v2_conditional", "rf_optimized", "xgb_optimized", "rf_drop_ttl", "rf_drop_timing", "rf_if_opt_cond"):
        c = result["matched"][name]["frontier"]
        axes[0].plot([100*p["fpr"] for p in c], [100*p["recall"] for p in c], marker=".", label=name)
    axes[0].set(xlim=(0, 5), ylim=(40, 100), xlabel="False-positive rate (%)", ylabel="Attack recall (%)", title="Frozen-policy interpolation")
    axes[0].legend(fontsize=8)
    names = ["rf_base", "rf_optimized", "xgb_optimized", "rf_drop_ttl", "rf_drop_timing", "rf_if_opt_cond"]
    block = family[(family.operation == "low") & (family.attack_family == "Fuzzers")].set_index("candidate")
    axes[1].bar(np.arange(len(names)), [100*block.loc[n, "recall"] for n in names], color=["#64748b", "#2563eb", "#059669", "#d97706", "#0891b2", "#9333ea"])
    axes[1].set_xticks(np.arange(len(names)), [n.replace("_", "\n") for n in names], fontsize=9)
    axes[1].set(ylim=(0, 100), ylabel="Fuzzer recall (%)", title="Actual grouped Low-mode Fuzzer detection")
    fig.suptitle("Development evidence only · no historical re-evaluation", fontsize=14)
    fig.savefig(OUT / "development_comparison.png", dpi=160); plt.close(fig)
    p = pd.read_csv(OUT / "group_permutation.csv")
    mdi = pd.read_csv(OUT / "group_impurity_importance.csv")
    groups = list(mdi.group.unique())
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    axes[0].barh(groups, [mdi.loc[mdi.group == g, "impurity_importance"].mean() for g in groups], color="#64748b")
    axes[0].set(xlabel="Mean RF impurity importance", title="Training feature reliance (biased diagnostic)")
    axes[1].barh(groups, [100*p.loc[p.group == g, "delta_f1"].mean() for g in groups], color="#d97706")
    axes[1].axvline(0, color="#333333", lw=.8)
    axes[1].set(xlabel="F1 change (percentage points)", title="Outer group permutation · fixed Low cutoff")
    fig.suptitle("Feature-group sensitivity · unchanged baseline RF", fontsize=14)
    fig.savefig(OUT / "feature_group_sensitivity.png", dpi=160); plt.close(fig)


def report():
    result, registration = read(OUT / "development.json"), read(OUT / "registration.json")
    errors, timing = read(OUT / "error_profiles.json"), read(OUT / "inference_timing.json")
    ablation_timing = read(OUT / "ablation_inference_timing.json")
    metrics, matched = result["metrics"], result["matched"]
    score_spaces = {n: ("raw negative IF score_samples" if n == "if_base_retuned" else "empirical normal-reference IF rank, not attack probability")
                    if n.startswith("if_") else "RF and IF scores with separately calibrated cutoffs" if n.startswith("rf_if_") or n in {"v1_hybrid", "v2_conditional"}
                    else "uncalibrated XGBoost binary score" if n.startswith("xgb_") else "uncalibrated RF binary score" for n in metrics}
    save(OUT / "policy_semantics.json", {"candidate_score_spaces": score_spaces,
        "helper_note": "Scalar threshold policies reuse V2's generic family='rf_retuned', attack cutoff and RF_score metadata fields. Those identify the >= comparator helper, not the fitted detector. Interpret actual scores by candidate alias using this mapping. No cutoff or prediction is changed by these annotations."})
    family = pd.read_csv(OUT / "per_family.csv")
    inc = pd.read_csv(OUT / "anomaly_incremental_value.csv").groupby(["candidate", "channel"]).sum(numeric_only=True).reset_index()
    slices = pd.read_csv(OUT / "error_feature_slices.csv")
    distributions = pd.read_csv(OUT / "error_feature_distributions.csv")
    permutation = pd.read_csv(OUT / "group_permutation.csv")
    shap_groups = pd.read_csv(OUT / "error_group_shap.csv")
    gaps = pd.read_csv(OUT / "generalization_gap.csv")
    peer_strata = pd.read_csv(OUT / "ablation_peer_strata.csv")
    best = sorted([n for n in MAIN if metrics[n]["low"]["fpr"] <= .03], key=lambda n: (-metrics[n]["low"]["recall"], metrics[n]["low"]["fpr"]))
    selected = best[0] if best else None
    best_ablation = sorted([n for n in metrics if (n.startswith("rf_drop_") or n == "rf_ttl_only") and metrics[n]["low"]["fpr"] <= .03],
                           key=lambda n: (-metrics[n]["low"]["recall"], metrics[n]["low"]["fpr"]))
    protected = preserve(record=True)
    for name, expected in registration["sources"].items(): assert digest(ROOT / "research" / name) == expected
    figures(result, family)
    def family_table(names, mode="low"):
        rows = []
        for f in sorted(set(family.attack_family)-{"Normal"}):
            block = family[(family.attack_family == f) & (family.operation == mode)].set_index("candidate")
            rows.append([f, int(block.iloc[0]["n"]), *[pct(block.loc[n, "recall"]) for n in names]])
        return table(["Recorded attack family", "Support", *names], rows)
    changes = []
    for n in ("rf_optimized", "xgb_optimized", "rf_if_opt_cond"):
        m, b = metrics[n]["low"], metrics["rf_base"]["low"]
        changes.append([n, f"{m['fp']-b['fp']:+,}", f"{m['fn']-b['fn']:+,}", f"{100*(m['fpr']-b['fpr']):+.3f}", f"{100*(m['recall']-b['recall']):+.3f}"])
    search_rows = []
    for fold in result["folds"]:
        for r in fold["search"]["supervised_search"] + fold["search"]["if_search"]:
            search_rows.append({"outer_fold": fold["fold"], "candidate": r["spec"]["id"], **{k: v for k, v in r["metric"].items() if k != "confusion_matrix"}})
    search_frame = pd.DataFrame(search_rows)
    search_frame.to_csv(OUT / "inner_search_metrics.csv", index=False)
    text = ["# SentinelAI targeted RF / XGBoost / IF optimization — 7 December 2026",
        "**Development-only research. No historical test re-evaluation and no deployment changes.** All V1/V2 models, previous research, website and launch files are preserved. The prior 54.40% historical Fuzzer recall is context; this run does not claim to have improved that historical result.",
        f"Highest Low-mode development recall among main detectors satisfying pooled FPR≤3%: **{selected or 'none feasible'}**. This ranking is development evidence, not an integration approval or independent confirmation.",
        f"Highest Low-mode recall among the fixed feature ablations satisfying that ceiling: **{best_ablation[0] if best_ablation else 'none feasible'}**. Ablations are registered comparisons, not fitting-only-selected feature configurations. Treat any winner as a hypothesis for nested feature selection and independent validation.",
        table(["Candidate vs retuned baseline RF", "Δ false alerts", "Δ misses", "Δ FPR (pp)", "Δ recall (pp)"], changes),
        "## Methods and selection boundaries",
        "Reuse the fixed 107,740-row development order, all five outer group folds and their original fit/tune/evaluation roles. Within each fitting role, use three family-stratified grouped validation folds. Each inner training pool reserves 20% groups for calibration. Fit preprocessing and models on inner training only, choose cutoffs on inner calibration only, rank parameters on inner validation only. Outer tuning/evaluation groups are excluded. Refit selected parameters on the outer fitting role, calibrate thresholds on outer tuning and measure outer evaluation. Selected parameters can differ between outer folds; this evaluates an optimization procedure, not one final production model.",
        "The registered grids contain six RF, three XGBoost and nine IF configurations. RF explores depth, tree count, feature subsampling, leaf size, bootstrap sample fraction, pruning, class balance and fitting-only Fuzzer weighting. XGBoost explores depth, shrinkage, child weight and L1/L2 regularization, using fixed trees and CPU hist without outer early stopping. Both algorithms share the exact rows and V1 encoding. Search counts and compute budgets are not equal; no exhaustive or compute-budget-matched optimization claim is made.",
        "Low uses a 2.5% calibration FPR margin against the fixed 3% evaluation ceiling; Balanced maximizes calibration F1; Maximum uses an 18% calibration ceiling. All candidates receive the same operating criteria. Original V1 and conditional V2 development results are copied from preserved development evidence only. Retuned RF reference counts reproduce exactly.",
        "Scalar policies share the V2 comparison helper and its legacy field labels (`rf_retuned`, `attack`, `RF_score`), including when applied to XGBoost or IF. These are comparator metadata, not detector identity. policy_semantics.json records the actual score space by candidate alias; IF ranks must not be presented as attack probabilities. The experimental format needs an explicit typed wrapper before any application integration.",
        "IF fits only normal inner training rows. Separate inner selections target standalone detection and conditional complementarity to baseline RF. IF grids cover tree count, max samples, feature subsampling and behavioral/no-TTL subsets. Protocol/service local models require ≥400 normal training rows (at most eight contexts); per-context normal calibration ranks require ≥100 reference rows, otherwise global fallback. These ranks are not attack probabilities. Contamination changes an unused offset when scoring with score_samples and is not a meaningful optimization knob here.",
        "For small supported local contexts, scikit-learn caps max_samples at the available normal training count; warnings during fitting record this expected behavior. It does not draw nonexistent rows. Context-specific empirical ranks have coarser tail resolution when calibration references are small.",
        "IF estimator fitting is normal-only, but parameter and threshold selection use known binary development labels. This is not a fully label-free selection pipeline and does not establish zero-day generalization.",
        f"Protocol `{registration['baseline_protocol_fingerprint']}`; split digest `{registration['split_semantic_sha256']}`; recipe `{registration['recipe_hash']}`. Sources and search rules were hashed before fitting. No historical predictions or test labels enter this workflow; old artifacts are hashed only as opaque bytes for preservation.",
        "## Main detector results",
        "Confusions are [[TN, FP], [FN, TP]]. All headline FP/FN refer to immediate alerts.", metric_table(metrics, MAIN),
        "![Development detector comparison](development_comparison.png)",
        "## Equivalent false-positive rates and recall",
        "Descriptive interpolation of nondominated outer operating points from tuning-frozen policies. Values represent expected randomized mixtures, not measured integer confusions, exact deployable cutoffs or test-tuned thresholds. V1/V2 references here have three original modes; fully retuned RF is the strong comparator.",
        table(["Candidate", "Recall @1% FPR", "Recall @3% FPR", "Recall @5% FPR", "FPR @90% recall", "FPR @95% recall", "FPR @98% recall"],
            [[n, *[pct(matched[n]["recall_at_fpr"][str(t)]) for t in (.01,.03,.05)], *[pct(matched[n]["fpr_at_recall"][str(t)]) for t in (.9,.95,.98)]]
             for n in [*MAIN, "rf_drop_ttl", "rf_drop_timing", "if_base_retuned", "if_optimized", "if_protocol", "if_service"]]),
        "Inner-reference-matched policies are also provided in metrics.csv: `match_rf_low_fpr`, `match_rf_low_recall` and Balanced equivalents. Their actual outer rates can differ from their inner targets. The full registered budget/recall ladder is retained for every new candidate.",
        table(["Candidate", "Calibration reference", "Actual outer FPR", "Actual outer recall", "FP", "FN"],
              [[n, op, pct(metrics[n][op]["fpr"]), pct(metrics[n][op]["recall"]), metrics[n][op]["fp"], metrics[n][op]["fn"]]
               for n in ("rf_optimized", "xgb_optimized", "rf_if_opt_cond") for op in ("match_rf_low_fpr", "match_rf_low_recall")]),
        "## Fuzzer diagnosis and family coverage",
        f"The retuned baseline RF misses **{errors['baseline_fuzzer_missed']:,} of {errors['fuzzer_support']:,} development Fuzzers**, recall **{pct(1-errors['baseline_fuzzer_missed']/errors['fuzzer_support'])}**. Of all Fuzzer rows, **{errors['fuzzer_rows_sharing_all40_inputs_with_normal']}** share the full cleaned 40-input vector with a normal row. Such conflicts limit perfect discrimination, but explain only part of the failures.",
        "Source TTL254 contains 16,093 of 16,150 development Fuzzers, 9,988 normal rows and 1,102 of 1,210 baseline false alerts. Fuzzer true positives, Fuzzer misses and normal false positives share median TTL tuple (254,252,1) for (sttl,dttl,ct_state_ttl). Broad TTL separation distinguishes many easy normal flows (median 31,29,0) but does not resolve these hard mixed-background cases. These associations do not prove a causal failure or real-network generalization.",
        table(["Feature", "Slice", "Fuzzers", "Fuzzer misses", "Fuzzer recall", "Normal", "False alerts"],
              [[r.feature, str(r.value), int(r.fuzzer), int(r.fuzzer_miss), pct(r.fuzzer_recall), int(r.normal), int(r.fp)]
               for r in slices[(slices.model == "rf_base") & slices.feature.isin(["proto", "service", "state"]) & (slices.fuzzer >= 100)].sort_values("fuzzer_miss", ascending=False).head(12).itertuples()]),
        table(["Cell", "Feature", "Q25", "Median", "Q75"],
              [[r.cell, r.feature, f"{r.q25:.4g}", f"{r.median:.4g}", f"{r.q75:.4g}"]
               for r in distributions[(distributions.model == "rf_base") & distributions.feature.isin(["spkts", "dbytes", "dur", "rate"])].itertuples()]),
        "The low false-alert cutoff trades recall in ambiguous backgrounds for fewer normal alerts. FTP Fuzzers are particularly weak in baseline development, while TCP/FIN accounts for most Fuzzer misses by volume. Full protocol/service/TTL/quartile slices and numeric distributions are saved separately; quartiles and TTL-context references come only from the corresponding fitting role.",
        table(["Candidate", "Operating mode", "Global FPR", "Fuzzer recall"],
              [[n, mode, pct(metrics[n][mode]["fpr"]), pct(family[(family.candidate == n) & (family.operation == mode) & (family.attack_family == "Fuzzers")].iloc[0].recall)]
               for n in ("rf_base", "rf_optimized", "xgb_optimized", "rf_drop_timing") for mode in MODES]),
        "Baseline Fuzzer recall is 52.02% at Low, 87.05% at Balanced and 99.04% at Maximum, using the same fitted forest in each outer fold. This is a decision-threshold tradeoff on development data, not an improvement in learned discrimination. Lowering cutoffs can recover Fuzzers but must be judged at equivalent FPR/recall; larger model capacity or family weights alone do not remove that tradeoff.",
        family_table(["rf_base", "rf_optimized", "xgb_optimized", "rf_drop_ttl", "rf_drop_timing", "rf_if_opt_cond"]),
        "These are binary detection recalls by recorded family, not attack-family predictions. Rare families have limited support. Report changes in all families rather than only Fuzzers.",
        "## Feature-group ablations and TTL reliance",
        "Each fixed ablation uses the original RF200/depth20 recipe, so it isolates a feature group rather than combining a group change with a new tuned model. Six disjoint groups cover all40 inputs. Thresholds are recalibrated on tuning rows. Original memberships remain fixed; new reduced-feature peer collisions are explicitly recorded in each fold JSON and can make reduced representations optimistic.",
        "Removing inputs also changes encoded dimensionality and the default sqrt feature-bagging count. These are pipeline ablations, not pure causal estimates of one feature group's information. A constant feature-bagging sensitivity analysis would be a separate registered follow-up.",
        metric_table(metrics, ["rf_base", *[n for n in metrics if n.startswith("rf_drop_") or n == "rf_ttl_only"]], ("low", "balanced")),
        table(["Ablation", "Input features", "Outer rows with reduced-input peer in fitting role"],
              [[name, len(result["folds"][0]["reduced_input_collisions"][name]["features"]),
                sum(f["reduced_input_collisions"][name]["evaluation_rows_with_reduced_feature_peer_in_fit"] for f in result["folds"])]
               for name in result["folds"][0]["reduced_input_collisions"]]),
        "A reduced-input peer is an exact match after removing a feature group. A promising ablation still needs regrouping sensitivity or independent time/site validation before claiming robustness; its recorded raw40-feature grouping does not guarantee independence in every reduced representation.",
        table(["Ablation", "Candidate", "Rows without reduced-input fitting peer", "False alerts", "Misses", "Fuzzer recall"],
              [[subset, name, int(block.n.sum()), int(block.fp.sum()), int(block.fn.sum()),
                pct(block.fuzzer_detected.sum()/block.fuzzer_support.sum()) if block.fuzzer_support.sum() else "N/A"]
               for (subset, name), block in peer_strata[~peer_strata.has_reduced_input_peer].groupby(["ablation", "candidate"])]),
        "The no-peer strata compare models on the same rows for each ablation and help assess whether exact reduced-input matches explain gains. They remain descriptive development subsets; very small TTL-only no-peer strata do not support generalization claims.",
        table(["Permuted group", "Mean ΔFPR (pp)", "Mean Δrecall (pp)", "Mean ΔF1 (pp)", "Mean ΔFuzzer recall (pp)"],
              [[g, *[f"{100*block[k].mean():+.3f}" for k in ("delta_fpr", "delta_recall", "delta_f1", "delta_fuzzer_recall")]] for g, block in permutation.groupby("group")]),
        "![Feature sensitivity](feature_group_sensitivity.png)",
        "Permutation jointly shuffles each group's columns using a fixed seed, retaining its internal tuple but breaking cross-group relationships. It stresses a fixed model/cutoff, not a realistic network intervention. Impurity importance is a biased training diagnostic, especially with correlated/high-cardinality features. TreeSHAP explains 10 seeded fold0 examples in each error/control cell; signed group sums, sample membership and additivity error are in error_group_shap.csv and error_shap.json. Neither explanation is causal or a population estimate.",
        table(["Sampled cell", "Feature group", "Mean signed SHAP score contribution"],
              [[cell, group, f"{block.shap_contribution.mean():+.4f}"] for (cell, group), block in shap_groups.groupby(["cell", "group"])]),
        "In these sampled misses TTL contributes positively (+0.1884 mean), as it does in detected Fuzzers (+0.2149). Connection-count contributions are more negative in misses (-0.1053 vs -0.0049), and volume contributions differ (-0.0579 vs +0.0665). Thus the model relies on TTL broadly, but missing Fuzzers cannot be attributed solely to a negative TTL effect. The samples are small, descriptive and specific to this RF/cutoff.",
        "## Optimized IF, protocol/service models and incremental value",
        metric_table(metrics, ["if_base_retuned", "if_optimized", "if_complement", "if_protocol", "if_service"]),
        family_table(["if_base_retuned", "if_optimized", "if_complement", "if_protocol", "if_service"]),
        "Standalone IF recall is insufficient evidence of added hybrid value: it may duplicate RF detections. The table below compares every hybrid against the same optimized RF decisions. Joint threshold changes can rescue some attacks and lose others; both directions are counted. The separate investigation policy uses the 99.5th normal tuning percentile and excludes RF alerts. Queue catches never erase immediate missed attacks.",
        table(["Candidate", "Channel", "Additional attacks", "Lost attacks", "Additional normal", "Suppressed normal"],
              [[r.candidate, r.channel, int(r.additional_attacks), int(r.lost_attacks), int(r.additional_normal), int(r.suppressed_normal)] for r in inc.itertuples()]),
        "Complementary IF parameters were selected against baseline RF inside fitting-only CV, then evaluated with optimized RF outside that search. Any mismatch is a measured limitation, not a reason to retune against outer or historical results. Protocol/service contexts are empirical benchmark strata, not evidence of live-network or novel-family detection.",
        "## Selected parameters, variability and inference cost",
        table(["Outer fold", "RF", "XGBoost", "Standalone IF", "Complementary IF", "Inner feasible RF/XGB/IF/complement"],
              [[f["fold"], *[f["search"]["selected"][k]["id"] for k in ("rf", "xgb", "if", "if_complement")], str(f["search"]["feasible"])] for f in result["folds"]]),
        "All parameter dictionaries and per-inner-fold confusion matrices, including unsuccessful candidates, are retained in registration.json and fold_*/search.json under the ignored cache. The fold JSON files embed those searches in the report directory too.",
        table(["Candidate", "Role", "Mean recall", "Mean FPR", "Mean F1"],
              [[name, role, *[pct(block[k].mean()) for k in ("recall", "fpr", "f1")]] for (name, role), block in gaps.groupby(["candidate", "role"])]),
        "Generalization-gap rows use the same tuning-frozen Low threshold on each fitting, tuning and evaluation role. Fitting scores are in-sample and optimistic; tuning scores selected thresholds; evaluation scores are held out. Rates are descriptive fold means with repeated fitting populations, not additional independent observations.",
        table(["Inner-search candidate", "Mean inner recall", "Mean inner FPR"],
              [[name, pct(block.recall.mean()), pct(block.fpr.mean())] for name, block in search_frame.groupby("candidate", sort=False)]),
        "These inner-search means average outer-specific fitting-only validation rates; the fitting populations repeat across outer roles, so they are parameter-selection evidence rather than independent performance estimates. inner_search_metrics.csv includes full inner confusion metrics. inner_search_per_family.csv also shows family weighting effects within those searches.",
        table(["Candidate", "Low fold recall mean ± SD", "Low fold FPR mean ± SD"],
              [[n, *[f"{100*np.mean([f['metrics'][n]['low'][k] for f in result['folds']]):.2f}% ± {100*np.std([f['metrics'][n]['low'][k] for f in result['folds']],ddof=1):.2f} pp" for k in ("recall", "fpr")]] for n in MAIN]),
        table(["Low paired delta vs baseline RF", "Metric", "Conditional 95% interval (pp)"],
              [[n, k, f"[{100*v[0]:+.3f}, {100*v[1]:+.3f}]"] for n, intervals in result["paired_delta_vs_rf_base_low_95"].items() for k, v in intervals.items()]),
        "Bootstrap intervals resample original input groups from fixed OOF predictions (200 replicates). They exclude parameter/candidate-selection uncertainty, retraining uncertainty, temporal dependence and benchmark reuse; they are not independent confirmatory confidence intervals.",
        table(["Candidate", "Mean ms", "Median ms", "p95 ms"], [[n, *[f"{v[k]:.2f}" for k in ("mean_ms", "p50_ms", "p95_ms")]] for n, v in timing["single_flow"].items()]), timing["scope"],
        table(["Separate matched ablation timing pass", "Mean ms", "Median ms", "p95 ms"], [[n, *[f"{v[k]:.2f}" for k in ("mean_ms", "p50_ms", "p95_ms")]] for n, v in ablation_timing["single_flow"].items()]), ablation_timing["scope"],
        "## Readiness and remaining limitations",
        "Keep all candidates experimental. This run intentionally has no historical evaluation gate, so a development gain cannot establish an improvement over the previously reported 54.40% historical Fuzzer result. Broad searches, family weighting, feature removal and local IFs may fail or trade recall for false alerts; use the measured tables and matched-rate comparisons. Retain unsuccessful results and do not choose new parameters after inspecting outer scores.",
        "The five-fold protocol uses raw cleaned input groups, not capture time, host or session groups. Duplicates, conflicting labels, known encoded collisions, rare-category pooling and population bias remain. TTL reliance can reflect benchmark capture design; high benchmark recall does not establish reliability at a new site. Need independent time/site validation, label quality review, realistic low-prevalence precision, alert/queue budgets and compatible feature extraction before integration. No deployed model was selected or replaced in this run.",
        "## Files, checks and reproduction",
        f"Protected pre-existing files checked: **{protected['files_checked']}**, changed: **{len(protected['changed'])}**. V1/V2 research, models, website and Windows launch compatibility are preserved. Large models/caches remain Git-ignored. No push or merge occurred.",
        "New implementation: research/optimize.py, opt_training.py, opt_policy.py, opt_diagnostics.py, opt_reporting.py, research/OPTIMIZATION.md and tests/test_optimization.py. Results are isolated under reports/targeted-opt-2026-12-07; large artifacts under data/processed/targeted-opt-2026-12-07. artifact_manifest.json supplies SHA-256 evidence checksums. [Reproduction instructions](../../research/OPTIMIZATION.md).",
        "## Primary implementation references",
        "[RF parameters](https://scikit-learn.org/1.6/modules/generated/sklearn.ensemble.RandomForestClassifier.html), [IF scores and parameters](https://scikit-learn.org/1.6/modules/generated/sklearn.ensemble.IsolationForest.html), [XGBoost parameters](https://xgboost.readthedocs.io/en/stable/parameter.html). Installed versions are recorded in environment.json; documentation does not supply this project's evaluation results."]
    text[5:5] = ["## Measured outcomes and recommendation",
        "**The fixed timing-feature ablation is the most promising research result; the optimized anomaly branch is not justified for immediate alerts. Keep the website and deployed models unchanged.** Feature removal still needs fitting-only feature selection and independent validation before an integration decision.",
        f"RF tuning changes Low misses from {metrics['rf_base']['low']['fn']:,} to {metrics['rf_optimized']['low']['fn']:,}, with false alerts {metrics['rf_base']['low']['fp']:,} to {metrics['rf_optimized']['low']['fp']:,}. Matched-3%-FPR interpolated recall improves from {pct(matched['rf_base']['recall_at_fpr']['0.03'])} to {pct(matched['rf_optimized']['recall_at_fpr']['0.03'])}. Original settings win three fitting-only searches; the leaf2/feature-subsampled/bootstrap-subsampled variant wins two. The deeper, strongly regularized, class-balanced and Fuzzer-weighted configurations did not win those registered searches; this is not proof that every alternative setting would fail.",
        f"Dropping timing/rate features yields Low recall {pct(metrics['rf_drop_timing']['low']['recall'])}, FPR {pct(metrics['rf_drop_timing']['low']['fpr'])}, F1 {pct(metrics['rf_drop_timing']['low']['f1'])}, {metrics['rf_drop_timing']['low']['fp']:,} false alerts and {metrics['rf_drop_timing']['low']['fn']:,} misses. That is 798 fewer misses and 14 additional false alerts versus retuned RF, with Fuzzer recall 55.93% versus 52.02%. At matched 3% FPR its interpolated recall is {pct(matched['rf_drop_timing']['recall_at_fpr']['0.03'])}; at matched 90% recall its FPR is {pct(matched['rf_drop_timing']['fpr_at_recall']['0.9'])} versus {pct(matched['rf_base']['fpr_at_recall']['0.9'])}. Every recorded family has equal or higher pooled Low recall in this ablation, though that does not establish uniform site/time robustness.",
        "Dropping TTL does not improve aggregate Low detection in this run, despite strong permutation reliance; retaining only TTL detects just 24.40% of all attacks and 0.27% of Fuzzers at its calibrated Low point. Removing volume or connection counts substantially hurts recall. High feature importance therefore does not establish that deleting that feature group will improve discrimination.",
        f"Depth6 XGBoost wins all fitting-only XGBoost searches but does not beat RF at the primary Low point: {metrics['xgb_optimized']['low']['fp']:,} false alerts and {metrics['xgb_optimized']['low']['fn']:,} misses, matched-3%-FPR recall {pct(matched['xgb_optimized']['recall_at_fpr']['0.03'])}. At 95% recall its interpolated FPR is {pct(matched['xgb_optimized']['fpr_at_recall']['0.95'])}, slightly below RF's {pct(matched['rf_base']['fpr_at_recall']['0.95'])}; the comparison depends on operating point. Use measured latency below rather than assuming a speed benefit.",
        f"Service-specific normal-only IF improves standalone Low recall from {pct(metrics['if_base_retuned']['low']['recall'])} to {pct(metrics['if_service']['low']['recall'])} while FPR changes from {pct(metrics['if_base_retuned']['low']['fpr'])} to {pct(metrics['if_service']['low']['fpr'])}. Its Fuzzer recall falls from 4.93% to 4.53%; the aggregate gain does not fix the difficult family. Protocol-specific IF reaches only {pct(metrics['if_protocol']['low']['recall'])} recall at {pct(metrics['if_protocol']['low']['fpr'])} FPR and is unsuccessful as a standalone detector.",
        "Conditional optimized IF rescues 52 attacks but loses 47 others, adding only five net detections with ten net additional false alerts over optimized RF at Low. Original IF with the same optimized RF adds 21 detections and five false alerts without those lost detections. Joint OR disables the IF alert branch in all five Low policies and reproduces RF decisions. These results do not support replacing RF alerts with the optimized IF or claiming new-attack detection.",
        "The service-specific IF has a more useful experimental investigation role: at the registered 0.5% normal-calibration queue rule, it catches 52 RF-missed attack flows and queues 249 normal flows, versus 25 attacks and 295 normal flows for original IF. This is a modest additional investigation signal. It does not erase immediate misses, establish real-world queue precision, or justify automatic response; a workload budget and independent validation are still needed.",
        "Next research step: preregister timing/feature selection within the fitting-only parameter search, check reduced-representation/session/time independence, and validate one frozen candidate on independent data with a realistic alert budget. Do not choose further parameters by repeatedly reopening historical results. No historical re-evaluation was performed here."]
    junit = OUT / "regression_tests.xml"
    if junit.exists():
        suites = ET.parse(junit).getroot().findall("testsuite")
        totals = {k: sum(int(s.attrib.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
        text.insert(-2, "Research/backend JUnit: " + ", ".join(f"{v} {k}" for k, v in totals.items()) + ". Existing frontend results: frontend_tests.txt.")
    if (OUT / "verification.json").exists(): text.insert(-2, "Independent saved-prediction, nested-membership and preservation checks: " + str(read(OUT / "verification.json")))
    (OUT / "REPORT.md").write_text("\n\n".join(text)+"\n", encoding="utf-8")
    files = [p for p in OUT.rglob("*") if p.is_file() and p.name != "artifact_manifest.json"]
    files += [p for p in CACHE.rglob("*") if p.is_file()]
    files += list((ROOT / "research").glob("opt*.py")) + [ROOT / "research/OPTIMIZATION.md", ROOT / "tests/test_optimization.py"]
    save(OUT / "artifact_manifest.json", {"created_utc": datetime.now(timezone.utc).isoformat(),
        "files_sha256": {str(p.relative_to(ROOT)).replace("\\", "/"): digest(p) for p in sorted(files)}})
