"""Render measured baseline evidence as Markdown, CSV and standalone scientific figures."""
from datetime import datetime, timezone
from hashlib import sha256
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from research.baseline import CACHE, OUT, RELEASE, ROOT, check_preservation, digest, read, save, tables_to_csv
from research.protocol import DETECTORS, METRICS, MODES

NAMES = {"supervised": "Random Forest", "anomaly": "Isolation Forest", "hybrid": "Hybrid"}
MODE_NAMES = {"maximum": "Maximum", "balanced": "Balanced", "low": "Low false alarm"}


def percent(value):
    if value is None or not np.isfinite(value):
        return "N/A"
    return f"{100 * value:.2f}%"


def table(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
                     + ["| " + " | ".join(str(v) for v in row) + " |" for row in rows])


def metrics_table(modes, uncertainty=False):
    rows = []
    for mode in MODES:
        for detector in DETECTORS:
            m = modes[mode][detector]
            rows.append([MODE_NAMES[mode], NAMES[detector], *[percent(m[k]) for k in ("accuracy", "precision", "recall", "f1", "fpr")],
                         f"{m['tn']:,}, {m['fp']:,}, {m['fn']:,}, {m['tp']:,}"])
    return table(["Mode", "Detector", "Accuracy", "Precision", "Recall", "F1", "FPR", "TN, FP, FN, TP"], rows)


def figures(reproduction, cv):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "figure.facecolor": "white", "savefig.facecolor": "white"})
    frozen = reproduction["tables"]["frozen_v1"]["strict"]
    fig, axes = plt.subplots(2, 3, figsize=(12, 7), layout="constrained")
    for row, mode in enumerate(("balanced", "low")):
        for col, detector in enumerate(DETECTORS):
            ax, metric = axes[row, col], frozen[mode][detector]
            cells = np.asarray(metric["confusion_matrix"])
            ax.imshow(cells, cmap="Blues", vmin=0, vmax=cells.max())
            for (y, x), value in np.ndenumerate(cells):
                ax.text(x, y, f"{value:,}", ha="center", va="center", fontsize=12,
                        color="white" if value > cells.max() * .55 else "#142b42")
            ax.set_xticks([0, 1], ["Normal", "Alert"])
            ax.set_yticks([0, 1], ["Normal", "Attack"])
            ax.set_title(f"{NAMES[detector]} · {MODE_NAMES[mode]}")
            ax.set_xlabel("Predicted")
            ax.set_ylabel("Actual")
    fig.suptitle("Frozen v1 · feature-disjoint historical test (73,790 flows)", fontsize=16)
    fig.savefig(OUT / "confusion_matrices.png", dpi=160)
    plt.close(fig)

    colors = {"supervised": "#155b8e", "anomaly": "#c47c19", "hybrid": "#007f79"}
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), layout="constrained")
    x = np.arange(3)
    for detector_index, detector in enumerate(DETECTORS):
        offset = (detector_index - 1) * .24
        for ax, key, title in zip(axes, ("fpr", "recall"), ("False-positive rate", "Attack recall")):
            values = np.array([cv["pooled"][m][detector][key] for m in MODES])
            ci = np.array([cv["pooled"][m][detector]["group_bootstrap_95"][key] for m in MODES])
            errors = np.maximum(0, np.vstack([values - ci[:, 0], ci[:, 1] - values])) * 100
            ax.bar(x + offset, values * 100, width=.22, color=colors[detector], label=NAMES[detector], yerr=errors, capsize=3)
            ax.set_xticks(x, [MODE_NAMES[m] for m in MODES])
            ax.set_ylabel("Percent")
            ax.set_title(title)
            ax.grid(axis="y", alpha=.18)
            ax.set_axisbelow(True)
    axes[0].legend(loc="upper right", fontsize=8)
    fig.suptitle("Grouped outer-fold predictions · bars pooled, whiskers group bootstrap 95%", fontsize=13)
    fig.savefig(OUT / "grouped_cv_tradeoff.png", dpi=160)
    plt.close(fig)

    effects = pd.read_csv(OUT / "error_shap_features.csv")
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    for ax, cell, direction in zip(axes, ("FP", "FN"), (False, True)):
        subset = effects.loc[effects["sample"] == f"balanced_{cell}"].sort_values("mean_signed", ascending=direction).head(8)
        subset = subset.iloc[::-1]
        ax.barh(subset.feature, subset.mean_signed, color=["#b74740" if v >= 0 else "#007f79" for v in subset.mean_signed])
        ax.axvline(0, color="#455b6b", linewidth=.8)
        ax.set_xlabel("Mean signed contribution to supervised score")
        ax.set_title(f"Balanced RF {cell} · {int(subset.n.iloc[0])} sampled flows")
    fig.suptitle("Error explanations · descriptive TreeSHAP samples, no causal claim", fontsize=14)
    fig.savefig(OUT / "error_feature_attributions.png", dpi=160)
    plt.close(fig)


def report():
    reproduction, cv, diagnostics = (read(OUT / f"{name}.json") for name in ("reproduction", "cross_validation", "diagnostics"))
    timing, protocol, environment = (read(OUT / f"{name}.json") for name in ("inference_timing", "protocol", "environment"))
    tables_to_csv(reproduction["tables"], OUT / "reproduction_metrics.csv")
    tables_to_csv({"nested_grouped_oof": {"development": cv["pooled"]}}, OUT / "cross_validation_metrics.csv")
    figures(reproduction, cv)
    cohorts = pd.read_csv(OUT / "error_cohorts.csv")
    shap_values = pd.read_csv(OUT / "error_shap_features.csv")
    if_sensitivity = pd.read_csv(OUT / "isolation_error_sensitivity.csv")
    leakage = diagnostics["leakage"]
    failures = reproduction["discrepancies"]
    sections = [
        "# SentinelAI v1 baseline reproduction and fixed evaluation protocol",
        "Measured on the restored original UNSW-NB15 partitions. This run reproduces and evaluates unchanged v1 architecture; it does not optimize or replace deployed models.",
        "## Reproduction against preserved results",
        f"Compared **{reproduction['comparisons']}** saved metric/threshold fields at absolute metric tolerance 1e-12, with exact confusion-count equality. **{len(failures)} discrepancies** were observed. Both frozen full/held-out artifacts and separately fitted full/four family-excluded replicas were evaluated. Original Random Forest validation/test metrics were also rescored.",
        "Frozen-versus-refit maximum official-test score differences: " + ", ".join(f"{k} = {v:.3g}" for k, v in diagnostics["frozen_vs_refit_max_score_delta"].items()) + ". Tiny floating-point differences are distinct from changed classification counts.",
        "Every comparison, including discrepancies, is retained in [saved_comparisons.csv](saved_comparisons.csv). All partition/mode/detector metrics are in [reproduction_metrics.csv](reproduction_metrics.csv).",
    ]
    if failures:
        sections.append(table(["Location", "Metric", "Saved", "Reproduced", "Delta"],
                              [[r[k] for k in ("location", "metric", "expected", "reproduced", "delta")] for r in failures]))
    sections += ["## Frozen v1: feature-disjoint historical test", metrics_table(reproduction["tables"]["frozen_v1"]["strict"]),
                 "Confusion ordering is **[[TN, FP], [FN, TP]]**, actual rows and predicted columns. Review records enter the analyst queue but are excluded from binary positives, matching v1 research semantics.",
                 "![Confusion matrices](confusion_matrices.png)",
                 "## Nested grouped development evaluation",
                 "Five family-stratified outer feature-group folds cover each of 107,740 deduplicated development rows exactly once. Each outer training pool has a fixed 20%-of-groups inner threshold holdout. RF fitting/preprocessing uses inner fitting rows; IF fitting/preprocessing uses only their normal rows. Thresholds see only inner tuning labels and scores. The frozen architecture is not hyperparameter-tuned in this run.",
                 metrics_table(cv["pooled"]),
                 "![Grouped CV trade-off](grouped_cv_tradeoff.png)",
                 "Fold mean and sample SD are descriptive variability estimates; the folds share training records and are not five independent experiments. Bootstrap intervals resample feature groups of fixed OOF predictions, conditional on these fits; they do not include full retraining uncertainty.",
                 table(["Mode", "Detector", "F1 mean ± SD", "Pooled F1 95% group interval", "Pooled FPR 95% group interval"],
                       [[MODE_NAMES[m], NAMES[d], f"{cv['fold_summary'][m][d]['f1']['mean']:.4f} ± {cv['fold_summary'][m][d]['f1']['sd']:.4f}",
                         "–".join(f"{v:.4f}" for v in cv["pooled"][m][d]["group_bootstrap_95"]["f1"]),
                         "–".join(percent(v) for v in cv["pooled"][m][d]["group_bootstrap_95"]["fpr"])] for m in MODES for d in DETECTORS]),
                 "## Duplicate records and leakage audit",
                 table(["Check", "Measured result"], [[k.replace("_", " "), v] for k, v in leakage.items() if isinstance(v, (int, float))]),
                 "Neither target nor the dropped ID/sequence columns occurs in the model schema. Exact raw-feature overlap is prevented by grouping and the strict filter. Rare-category encoding can map different raw records to identical model inputs; representation overlap is reported separately and is not proof of target leakage. Near-duplicates, related sessions and time/site overlap cannot be fully audited from these endpoint/time-stripped partitions.",
                 "## Dataset bias and generalization",
                 table(["Population", "Rows", "Normal", "Attack", "Attack prevalence"],
                       [[name, p["rows"], p["normal"], p["attack"], percent(p["attack_prevalence"])] for name, p in diagnostics["populations"].items()]),
                 "The strict filter changes population composition. Random/grouped within-training estimates and test results are not interchangeable. Large validation-to-test changes indicate a generalization/distribution gap; this evidence alone cannot attribute the entire gap to overfitting. FPR is conditional on benign traffic, so its shift cannot be explained by attack prevalence alone.",
                 table(["Feature", "Fitting→strict KS distance", "Fitting median", "Strict median"],
                       [[r["feature"], f"{r['ks_distance']:.4f}", f"{r['fitting_median']:.4g}", f"{r['evaluation_median']:.4g}"] for r in diagnostics["largest_numeric_shift"]]),
                 "Full descriptive shifts are in [numeric_distribution_shift.csv](numeric_distribution_shift.csv) and [categorical_distribution_shift.csv](categorical_distribution_shift.csv). No mass p-value claim or causal feature claim is made.",
                 "## False positives, missed attacks and incremental hybrid cost",
                 table(["Mode", "Attacks recovered beyond RF", "Additional false alerts", "Review queue records"],
                       [[MODE_NAMES[r["mode"]], r["rescued_attacks"], r["added_false_positives"], r["review_records"]] for r in diagnostics["incremental_cost"]]),
                 "Family rows below measure binary attack detection, not family classification:"]
    family = cohorts.loc[(cohorts["feature"] == "attack_cat") & (cohorts["value"] != "Normal") &
                         (cohorts["mode"] == "balanced") & (cohorts["detector"] == "hybrid")].sort_values("fn", ascending=False)
    sections.append(table(["Family", "Support", "Misses", "Recall"], [[r.value, int(r.n), int(r.fn), percent(r.recall)] for r in family.itertuples()]))
    benign = cohorts.loc[(cohorts["mode"] == "balanced") & (cohorts["detector"] == "hybrid") &
                         (cohorts["feature"] == "service") & ((cohorts["tn"] + cohorts["fp"]) >= 30)].sort_values("fp", ascending=False).head(6)
    sections += ["Benign-service false-alert cohorts (at least 30 normal flows; all smaller cohorts remain in the CSV):", table(["Service", "Normal flows", "False positives", "FPR"],
                 [[r.value, int(r.tn + r.fp), int(r.fp), percent(r.fpr)] for r in benign.itertuples()]),
                 "Full cohorts and traceable test-row examples are in [error_cohorts.csv](error_cohorts.csv) and [error_examples.csv](error_examples.csv). Small cohorts should not drive feature selection.",
                 "## Features associated with incorrect predictions",
                 f"Signed TreeSHAP was computed on {diagnostics['shap']['unique_sample_rows']} unique historical-test error/control flows (cap 16 per mode/cell). Maximum score reconstruction error: {diagnostics['shap']['maximum_additivity_error']:.3g}. These are descriptive samples, not population-wide causal estimates.",
                 "![Error feature attributions](error_feature_attributions.png)"]
    development_path = OUT / "development_error_features.json"
    if development_path.exists():
        development = read(development_path)
        development_shap = pd.read_csv(OUT / "development_error_shap.csv")
        development_if = pd.read_csv(OUT / "development_isolation_sensitivity.csv")
        sections += ["### Training-only development explanations",
                     development["scope"],
                     f"The reconstructed unchanged baseline fold differs from its cached OOF scores by at most {development['maximum_difference_from_cached_oof_scores']:.3g}. TreeSHAP explains {development['shap_sample_rows']} outer-fold flows with maximum additive error {development['maximum_shap_additivity_error']:.3g}. No historical-test labels enter this explanation set.",
                     development["selection_warning"]]
        for cell, ascending in (("FP", False), ("FN", True)):
            top = development_shap.loc[development_shap.cell == cell].sort_values("mean_signed", ascending=ascending).head(6)
            sections += [f"Training-only RF {cell}:", table(["Feature", "Mean signed SHAP", "Sample n"],
                         [[r.feature, f"{r.mean_signed:+.4f}", int(r.n)] for r in top.itertuples()])]
        for cell in ("FP", "FN"):
            top = development_if.loc[development_if.cell == cell].sort_values("mean_absolute_change", ascending=False).head(5)
            sections += [f"Training-only IF {cell} reference sensitivity (non-additive, non-causal):",
                         table(["Feature", "Mean absolute score change", "Sample n"],
                               [[r.feature, f"{r.mean_absolute_change:.5f}", int(r.n)] for r in top.itertuples()])]
        sections += ["The remaining RF attribution tables describe the separate historical strict-test samples. Keep them distinct from training-only development evidence."]
    for name, ascending in [("balanced_FP", False), ("balanced_FN", True), ("low_FP", False), ("low_FN", True)]:
        top = shap_values.loc[shap_values["sample"] == name].sort_values("mean_signed", ascending=ascending).head(6)
        sections += [f"### Random Forest {name.replace('_', ' ')}",
                     table(["Feature", "Mean signed SHAP", "Mean absolute SHAP", "Sample n"],
                           [[r.feature, f"{r.mean_signed:+.4f}", f"{r.mean_absolute:.4f}", int(r.n)] for r in top.itertuples()])]
    sections += ["### Isolation Forest error sensitivity",
                 "This measures changes in actual -score_samples after replacing one input with its normal-fitting median/mode. It is not SHAP, not additive, and not a causal or valid-flow counterfactual; dependent derived inputs can become inconsistent."]
    for cell in ("FP", "FN"):
        top = if_sensitivity.loc[if_sensitivity.cell == cell].sort_values("mean_absolute_change", ascending=False).head(6)
        sections += [f"{cell} sensitivity:", table(["Feature", "Mean score reduction at reference", "Mean absolute change", "Sample n"],
                     [[r.feature, f"{r.mean_score_reduction_when_referenced:+.5f}", f"{r.mean_absolute_change:.5f}", int(r.n)] for r in top.itertuples()])]
    sections += ["## Inference time",
                 table(["Timed segment", "Mean ms", "Median ms", "p95 ms"],
                       [[name, f"{r['mean_ms']:.3f}", f"{r['p50_ms']:.3f}", f"{r['p95_ms']:.3f}"] for name, r in timing["single_flow"].items()]),
                 f"Warmed full-partition batch inference: median **{timing['batch_median_ms_per_flow']:.5f} ms/flow**, three repetitions of {timing['batch_rows']:,} flows. Per-flow and batch timing differ substantially and must not be substituted for one another.",
                 timing["scope"], timing["comparison_caution"],
                 "## Fixed protocol for future v2 comparisons",
                 f"Protocol fingerprint: `{protocol['fingerprint']}`. Split membership fingerprint: `{protocol['split_semantic_sha256']}`.",
                 "1. Reuse the exact dataset hashes, cleaned row order and persisted outer/inner memberships. Never move identical feature groups between roles.",
                 "2. Use grouped inner CV inside each fitting role for candidate selection. Fit optional calibration from fitting-only OOF scores. Select thresholds using the reserved inner tuning role. Fit neither preprocessing nor detectors on outer evaluation rows.",
                 "The unchanged v1 threshold selector defines the reference. A v2 candidate may pre-register a different fusion/threshold procedure inside the same training-only roles and budgets; its procedure and selected operating points must be captured in the frozen candidate configuration.",
                 "3. Report all five outer folds and pooled OOF predictions. Primary comparison is Low-mode recall subject to observed outer FPR ≤3%; if no candidate meets this budget, report none feasible. Also report Balanced F1, Maximum recall, family recall, confusion counts, incremental TP/FP and timing.",
                 "4. Freeze configuration, code/artifact hashes and thresholds before accessing historical official/strict test labels for a v2 candidate. Log candidate/evaluation accesses; do not revise a candidate in response to those results.",
                 "The implemented `research.freeze` CLI snapshots configuration, thresholds, selection evidence and model hashes, verifies unchanged inputs, and records test accesses. It provides provenance/change control; it is not a data-access sandbox or proof that no person inspected tests.",
                 "5. The original v1 full split remains the fixed final fit/tune role for post-freeze historical comparisons. A different final refit/calibration scheme requires a separately registered protocol; tuning labels cannot silently be moved into final fitting.",
                 "6. Official and strict test populations have already informed this project, including this diagnostic report. They remain historical benchmarks, not newly untouched confirmatory data. Independent authorized time/site data are required for a genuinely new final-validation claim.",
                 "Persisted memberships and row-level predictions/replicas live under the Git-ignored data/processed run folder. The protocol and code remain reproducible and auditable without committing the datasets or replicas.",
                 "## Readiness and remaining limitations",
                 "Ready to develop v2 in isolation: baseline artifacts and retraining have been checked, grouped roles are fixed, metrics and timings are measured, and error diagnostics identify concrete weaknesses. This phase did not optimize or replace deployed models. Readiness does not establish that v2 will improve both errors or generalize to a campus network.",
                 "Remaining limitations: one fixed five-fold design (not repeated-seed CV), exact-feature grouping rather than session/time/site grouping, historically exposed test data, limited descriptive explanation samples, and no real packet-capture or operational alert-budget validation. If representation-aware or stricter grouping is adopted, register it as a separate sensitivity protocol and refit both v1 and v2 under its memberships; do not silently change this baseline.",
                 "Original tracked files, including pre-existing uncommitted edits, are checked against their actual starting bytes. No push, merge, or deployment was performed.",
                 "## Reproduction commands",
                 "From the repository root, use the separate research interpreter:",
                 "```powershell\n& ..\\..\\work\\sentinel-research-venv\\Scripts\\python.exe -m pytest -q tests/test_baseline_protocol.py\n& ..\\..\\work\\sentinel-research-venv\\Scripts\\python.exe -u -m research.baseline --phase all\n```",
                 "Phases are checkpointed. To repeat from fresh data/fit caches, choose a new research run name in a separate research copy; do not overwrite the frozen result directory or original release. Cache pickles are trusted locally generated files only.",
                 "## Evidence inventory",
                 "[protocol.json](protocol.json) · [split_summary.json](split_summary.json) · [environment.json](environment.json) · [reproduction.json](reproduction.json) · [cross_validation.json](cross_validation.json) · [diagnostics.json](diagnostics.json) · [inference_timing.json](inference_timing.json) · [preservation.json](preservation.json)"]
    junit = OUT / "protocol_tests.xml"
    if junit.exists():
        suites = list(ET.parse(junit).getroot().iter("testsuite"))
        totals = {key: sum(int(s.attrib.get(key, 0)) for s in suites) for key in ("tests", "failures", "errors", "skipped")}
        sections += ["## Protocol implementation checks",
                     f"JUnit evidence: **{totals['tests']} tests**, {totals['failures']} failures, {totals['errors']} errors, {totals['skipped']} skipped. Tests cover group isolation, deterministic memberships, threshold-role separation, altered outer labels, metric orientation, bootstrap reproducibility, protected output paths, dataset integrity guards, artifact freeze and test-access logging. [JUnit record](protocol_tests.xml)"]
    (OUT / "REPORT.md").write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    source_hashes = {str(p.relative_to(ROOT)): digest(p) for p in (ROOT / "research").glob("*.py")}
    source_hashes.update({str(p.relative_to(ROOT)): digest(p) for p in
                         (ROOT / "research/README.md", ROOT / "tests/test_baseline_protocol.py")})
    check_preservation()
    manifest = {"completed_utc": datetime.now(timezone.utc).isoformat(), "protocol_fingerprint": protocol["fingerprint"],
                "source_sha256": source_hashes, "reported_discrepancies": len(failures),
                "original_files_unchanged": not read(OUT / "preservation.json")["changed"],
                "ignored_cache_artifacts_sha256": {str(p.relative_to(ROOT)): digest(p) for p in CACHE.iterdir() if p.is_file()},
                "files": {p.name: digest(p) for p in OUT.iterdir() if p.is_file() and p.name != "manifest.json"}}
    save(OUT / "manifest.json", manifest)
