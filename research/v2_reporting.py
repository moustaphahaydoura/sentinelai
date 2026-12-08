"""Render measured V2 evidence. Never select or modify candidate parameters."""
from datetime import datetime, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from research.freeze import verify_freeze
from research.v2 import CACHE, FAMILIES, MODES, OUT, ROOT, digest, preserve, read, save

NAMES = {"rf_original": "RF original", "v1_original": "V1 hybrid", "rf_retuned": "RF retuned",
         "joint_or": "Joint OR", "conditional": "Conditional OR", "separate_anomaly": "Separate investigation",
         "learned_fusion": "Learned fusion"}
COLORS = ["#64748b", "#b45309", "#2563eb", "#a855f7", "#059669", "#0891b2", "#e11d48"]


def pct(x):
    return "N/A" if x is None or not np.isfinite(x) else f"{100*x:.2f}%"


def table(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
                     + ["| " + " | ".join(map(str, row)) + " |" for row in rows])


def metrics_table(metrics, modes=MODES):
    rows = []
    for mode in modes:
        for family, ops in metrics.items():
            m = ops[mode]
            rows.append([mode, NAMES[family], *[pct(m[k]) for k in ("accuracy", "precision", "recall", "f1", "fpr")],
                         ", ".join(f"{m[k]:,}" for k in ("tn", "fp", "fn", "tp"))])
    return table(["Mode", "Candidate", "Accuracy", "Precision", "Recall", "F1", "FPR", "TN, FP, FN, TP"], rows)


def per_family(path, selected, mode="low"):
    data = pd.read_csv(path)
    chosen = list(dict.fromkeys(["rf_original", "v1_original", "rf_retuned", selected]))
    rows = []
    for name in sorted(set(data.attack_family) - {"Normal"}):
        block = data[(data.attack_family == name) & (data.operation == mode)].set_index("candidate")
        rows.append([name, int(block.iloc[0]["n"]), *[pct(block.loc[f, "attack_recall"]) for f in chosen]])
    return table(["Recorded family", "Attacks", *[NAMES[f] for f in chosen]], rows)


def checks(development, historical, registration):
    selected = development["selected_v2_family"]
    limits = registration["integration_research_checks"]
    rows, result = [], {}
    for label, metrics, path in [
        ("Grouped development", development["metrics"], OUT / "development_per_family.csv"),
        ("Historical strict", historical["results"]["strict"]["metrics"], OUT / "historical_strict_per_family.csv")]:
        s, r = metrics[selected]["low"], metrics["rf_retuned"]["low"]
        family = pd.read_csv(path)
        family = family[(family.operation == "low") & (family.attack_family != "Normal")]
        a = family[family.candidate == selected].set_index("attack_family")
        b = family[family.candidate == "rf_retuned"].set_index("attack_family")
        drops = [(name, float(a.loc[name, "recall"] - b.loc[name, "recall"]))
                 for name in a.index if a.loc[name, "n"] >= limits["family_min_support"]]
        worst = min(drops, key=lambda p: p[1]) if drops else ("N/A", 0.)
        result[label] = {"fpr_within_3_percent": s["fpr"] <= .03,
                         "recall_noninferiority_check": s["recall"] >= r["recall"] - limits["global_recall_drop_limit_vs_RF_retuned"],
                         "family_noninferiority_check": worst[1] >= -limits["family_recall_drop_limit"],
                         "worst_supported_family": worst[0], "worst_family_recall_delta": worst[1],
                         "fp_delta_vs_rf_retuned": s["fp"] - r["fp"], "fn_delta_vs_rf_retuned": s["fn"] - r["fn"]}
        c = result[label]
        rows.append([label, str(c["fpr_within_3_percent"]), str(c["recall_noninferiority_check"]),
                     str(c["family_noninferiority_check"]), f"{worst[0]} {100*worst[1]:+.2f} pp",
                     f"{c['fp_delta_vs_rf_retuned']:+,}", f"{c['fn_delta_vs_rf_retuned']:+,}"])
    return result, table(["Population", "FPR ≤3%", "Recall drop ≤0.5 pp", "Family drop ≤2 pp (n≥100)",
                          "Worst supported family vs RF", "Δ FP vs RF", "Δ misses vs RF"], rows)


def figures(development, historical):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "savefig.facecolor": "white"})
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), layout="constrained")
    for family, color in zip(FAMILIES, COLORS):
        curve = development["matched"][family]["frontier"]
        x, y = [100*p["fpr"] for p in curve], [100*p["recall"] for p in curve]
        for ax in axes: ax.plot(x, y, marker=".", ms=4, color=color, label=NAMES[family], alpha=.85)
    axes[0].set(xlim=(0, 5), ylim=(45, 100), title="Low false-positive region")
    axes[1].set(xlim=(0, 30), ylim=(75, 100), title="Broader operating range")
    for ax in axes:
        ax.set_xlabel("False-positive rate (%)")
        ax.set_ylabel("Attack recall (%)")
        ax.grid(alpha=.15)
    axes[1].legend(fontsize=8, loc="lower right")
    fig.suptitle("Grouped development · frozen-policy frontier interpolation", fontsize=14)
    fig.savefig(OUT / "development_frontiers.png", dpi=160)
    plt.close(fig)
    selected = development["selected_v2_family"]
    chosen = list(dict.fromkeys(["rf_original", "v1_original", "rf_retuned", selected]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    for ax, title, metrics in [(axes[0], "Grouped development (107,740 flows)", development["metrics"]),
                               (axes[1], "Historical strict (73,790 flows)", historical["results"]["strict"]["metrics"])]:
        x = np.arange(len(chosen))
        ax.bar(x-.18, [metrics[f]["low"]["fp"] for f in chosen], .36, label="False alerts", color="#d97706")
        ax.bar(x+.18, [metrics[f]["low"]["fn"] for f in chosen], .36, label="Immediate misses", color="#475569")
        ax.set_xticks(x, [NAMES[f].replace(" ", "\n") for f in chosen], fontsize=9)
        ax.set_title(title, fontsize=11)
        ax.set_ylabel("Flows")
        ax.legend(fontsize=8)
    fig.suptitle("Low mode · actual measured counts", fontsize=14)
    fig.savefig(OUT / "false_alerts_and_misses.png", dpi=160)
    plt.close(fig)


def report():
    development, historical, registration = [read(OUT / p) for p in ("development.json", "historical.json", "registration.json")]
    timing, config = [read(OUT / p) for p in ("inference_timing.json", "final_config.json")]
    freeze = verify_freeze(OUT / "selected_freeze.json")
    protected = preserve(record=True)
    verification = read(OUT / "verification.json") if (OUT / "verification.json").exists() else None
    verification_note = (f"Independent verification recomputed {verification['metric_records_recomputed']} saved metric records, "
                         f"checked one-time outer coverage and all {verification['outer_meta_folds_group_disjoint']} meta cross-fit memberships; "
                         "see `verification.json`. The verification utility is saved outside the project at `../../work/verify_v2_evidence.py` (relative to the repository root)."
                         if verification else "Independent saved-evidence verification has not been run for this execution.")
    selected = development["selected_v2_family"]
    result, check_table = checks(development, historical, registration)
    # No report logic changes the frozen architecture, fitted artifacts or thresholds.
    save(OUT / "integration_checks.json", result)
    figures(development, historical)
    low, strict = development["metrics"], historical["results"]["strict"]["metrics"]
    summary = [f"# SentinelAI experimental V2 comparison — 7 December 2026",
        f"Selected experimental family: **{NAMES[selected]}**. Strongest Low-mode development detector including RF: **{NAMES[development['best_detector_including_RF']] if development['best_detector_including_RF'] else 'none feasible'}**.",
        f"Selection met the fixed pooled development FPR ceiling: **{development['primary_feasible']}**. No deployed model or website was changed. The selected candidate and all thresholds were frozen before V2 historical testing.",
        "## Recommendation",
        "Keep V2 experimental. Integration requires evidence of an incremental benefit over the retuned RF comparator, an acceptable false-alert/miss tradeoff across families, an operational queue budget and independent network validation. The measured research checks below inform that decision; they are not deployment safety guarantees.",
        f"Selected Low vs retuned RF: development **{low[selected]['low']['fp']-low['rf_retuned']['low']['fp']:+,} false alerts**, **{low[selected]['low']['fn']-low['rf_retuned']['low']['fn']:+,} immediate misses**; historical strict **{strict[selected]['low']['fp']-strict['rf_retuned']['low']['fp']:+,} false alerts**, **{strict[selected]['low']['fn']-strict['rf_retuned']['low']['fn']:+,} immediate misses**.",
        "Conditional fusion wins the preregistered Low-mode development ranking, but its advantage over retuned RF is small and spends additional false alerts. At matched 3% FPR, interpolated recall is slightly below retuned RF. Retuned RF is the strongest practical detection comparator; separate anomaly investigation is a useful experimental workflow option with identical immediate predictions. Joint OR disables its immediate IF branch in all five Low-mode folds and reproduces retuned RF. Learned fusion does not improve Low-mode recall or FPR over retuned RF. These are unsuccessful fusion gains, not hidden positive results.",
        f"The selected candidate's historical strict Low FPR is **{pct(strict[selected]['low']['fpr'])}**, exceeding the fixed 3% ceiling despite development FPR **{pct(low[selected]['low']['fpr'])}**. Relative to original V1 on that historical set, it changes false alerts by **{strict[selected]['low']['fp']-strict['v1_original']['low']['fp']:+,}** and misses by **{strict[selected]['low']['fn']-strict['v1_original']['low']['fn']:+,}**. Its strict Low F1 ({100*strict[selected]['low']['f1']:.4f}%) is slightly below retuned RF ({100*strict['rf_retuned']['low']['f1']:.4f}%). The false-alert target therefore does not transfer to the historical distribution. V2 is **not ready for deployment integration**; retain the experimental branch and use RF thresholding plus a separate anomaly queue as the next research direction, subject to new validation.",
        check_table,
        "## Protocol and leakage controls",
        "The original 107,740 deduplicated training rows and exact five grouped outer folds are reused. Each fold reserves disjoint fitting, tuning and evaluation feature groups. RF200/depth20 and normal-only IF120/max_samples512 remain unchanged. Both base preprocessors fit only on their fitting roles. No historical labels are loaded during V2 development.",
        "The lightweight fusion is StandardScaler + LogisticRegression(C=1), using clipped RF log-odds, IF novelty and their interaction. Within each outer fitting role, three GroupKFold base fits generate one unseen-group prediction per meta row. The meta scaler and labels use only that role. Global outer OOF scores are not reused for meta training. Tuning rows never fit base models or the fusion model. Outer evaluation rows never choose that fold's thresholds.",
        "Low uses a preregistered 2.5% inner FPR ceiling (0.5 pp margin against the fixed 3% outer ceiling), equally for retuned RF and all new families. Balanced maximizes inner F1; Maximum maximizes recall under an 18% inner FPR ceiling. Joint OR searches all RF cutoffs and seven normal IF quantiles plus IF-off; conditional OR additionally searches registered RF floors 0/.10/.25/.40/.60. New architectures are selected on pooled grouped development Low recall under 3% FPR, with registered ties. This is model selection evidence, not a fresh confirmatory estimate of the winner.",
        "Separate investigation intentionally has exactly the same immediate predictions as retuned RF. RF/IF anomalies below the immediate cutoff enter a disjoint investigation queue; near-cutoff rows may enter review. Queue hits do not remove immediate missed attacks. Original RF/V1 modes remain unchanged and reproduce the baseline counts.",
        f"Protocol fingerprint: `{registration['baseline_protocol_fingerprint']}`. Recipe: `{registration['recipe_hash']}`. Baseline split semantic hash: `{registration['split_semantic_sha256']}`.",
        "## Grouped development: all candidates",
        "Headline confusion matrices are ordered [[TN, FP], [FN, TP]]. FP means a normal flow receiving an immediate alert; FN means an attack without an immediate alert.",
        metrics_table(development["metrics"]),
        "![Frozen policy frontiers](development_frontiers.png)",
        "## Comparisons at matched rates",
        "The following values interpolate nondominated outer operating points whose policies were frozen on inner tuning rows. They are expected randomized mixtures, not measured integer confusion matrices or deployable thresholds. They are diagnostic only, never used to select a test threshold. The original V1/RF frontier has three original modes plus literal alert-none/all endpoints; retuned RF has the full registered ladder and is the stronger comparator.",
        table(["Candidate", "Recall at 1% FPR", "Recall at 3% FPR", "Recall at 5% FPR", "FPR at 90% recall", "FPR at 95% recall", "FPR at 98% recall"],
              [[NAMES[f], *[pct(development["matched"][f]["recall_at_fpr"][str(t)]) for t in (.01, .03, .05)],
                *[pct(development["matched"][f]["fpr_at_recall"][str(t)]) for t in (.9, .95, .98)]] for f in FAMILIES]),
        "Calibration-matched policies below use each fold's inner RF/V1 reference FPR or recall, then measure actual outer rates. Exact outer equality is not promised, because the distributions differ. Every reference/mode combination is also in `development_metrics.csv`.",
        table(["Candidate", "Inner reference operation", "Actual outer FPR", "Actual outer recall", "FP", "Misses"],
              [[NAMES[f], op, pct(development["metrics"][f][op]["fpr"]), pct(development["metrics"][f][op]["recall"]),
                development["metrics"][f][op]["fp"], development["metrics"][f][op]["fn"]]
               for f in FAMILIES[2:] for op in ("match_v1_low_fpr", "match_v1_low_recall", "match_rf_low_fpr", "match_rf_low_recall")]),
        "## Variability and per-family detection",
        "Each family below is a ground-truth slice of binary attack detection. The detector does not predict attack-family labels. All candidate/mode/family metrics and misses are in `development_per_family.csv`.",
        per_family(OUT / "development_per_family.csv", selected),
        table(["Candidate", "Low recall mean ± fold SD", "Low FPR mean ± fold SD"],
              [[NAMES[f], *[f"{100*np.mean([fold['metrics'][f]['low'][k] for fold in development['folds']]):.2f}% ± {100*np.std([fold['metrics'][f]['low'][k] for fold in development['folds']], ddof=1):.2f} pp" for k in ("recall", "fpr")]] for f in FAMILIES]),
        table(["Selected minus retuned RF, Low", "Conditional 95% group-bootstrap interval (pp)"],
              [[k, f"[{100*v[0]:+.3f}, {100*v[1]:+.3f}]"] for k, v in development["paired_low_delta_vs_rf_retuned_95"].items()]),
        development["paired_interval_scope"],
        "## Historical evaluation after freeze",
        f"Final models use the original-v1 **{config['fit_rows']:,} fitting / {config['tune_rows']:,} tuning** training roles. The exact original frozen RF/IF base bundle is reused read-only; final logistic fusion uses three group-cross-fitted training-only base fits. Selected family: {NAMES[selected]}. Unselected new architectures were not scored on historical labels. RF original, V1 and retuned RF are the preregistered baselines.",
        f"Frozen at `{freeze['frozen_utc']}`; candidate fingerprint `{freeze['candidate_fingerprint']}`. See `historical_access.jsonl` for post-freeze access. All RF/V1 original historical confusion cells reproduce the saved baseline: **{historical['baseline_regression_passed']}**.",
        table(["Frozen Low candidate", "RF/fusion cutoff", "IF immediate cutoff", "RF gate floor", "Investigation cutoff"],
              [[NAMES[f], *[f"{config['policies'][f]['low'][k]:.9f}" for k in ("attack", "anomaly", "floor", "queue")]] for f in FAMILIES]),
        "Cutoff 2 disables an IF/queue branch. The learned-fusion cutoff applies to its uncalibrated fusion score, rather than the RF score. RF original ignores the IF cutoff. Full settings for all modes and registered comparison operations are frozen in `final_config.json`.",
        "### Feature-disjoint historical set (73,790 rows)",
        metrics_table(strict),
        per_family(OUT / "historical_strict_per_family.csv", selected),
        "Fuzzers remain the major gap: the selected Low policy detects only 54.40% of 5,801 strict historical Fuzzer attacks, missing 2,645. This dominates the remaining misses despite high recall for Generic attacks. Worms have only 44 strict examples, so their high measured recall is uncertain. Aggregate recall must not be presented as uniform family coverage.",
        "### Official historical set (82,332 rows)",
        metrics_table(historical["results"]["official"]["metrics"]),
        "The strict set removes feature peers anywhere in official training. Both sets were examined in earlier work and are historically exposed. No post-test model/threshold changes were made. A new time/site dataset is required for an independent confirmatory claim.",
        "![Actual false alerts and misses](false_alerts_and_misses.png)",
        "## Investigation workload and inference time",
        table(["Development Low candidate", "Immediate FP", "Immediate misses", "Investigation attacks", "Investigation normal", "Review flows"],
              [[NAMES[f], low[f]["low"]["fp"], low[f]["low"]["fn"], low[f]["low"]["investigation_attacks"], low[f]["low"]["investigation_normal"], low[f]["low"]["review_flows"]] for f in FAMILIES]),
        table(["Historical strict Low candidate", "Immediate FP", "Immediate misses", "Investigation attacks", "Investigation normal", "Review flows"],
              [[NAMES[f], strict[f]["low"]["fp"], strict[f]["low"]["fn"], strict[f]["low"]["investigation_attacks"], strict[f]["low"]["investigation_normal"], strict[f]["low"]["review_flows"]] for f in strict]),
        table(["Candidate", "Mean ms", "Median ms", "p95 ms"], [[NAMES[f], *[f"{timing['single_flow'][f][k]:.2f}" for k in ("mean_ms", "p50_ms", "p95_ms")]] for f in FAMILIES]),
        timing["scope"],
        "## Limitations and unsuccessful paths",
        "A selected fusion must beat the retuned RF baseline to justify detection complexity. A lower FP count accompanied by more misses is a tradeoff, not an unconditional improvement. Separate investigation changes response workflow, not immediate accuracy. OR rules can spend their FP budget on IF anomalies that add little attack recall. Learned fusion can inherit training/calibration distribution shift; its score is not a calibrated probability and can worsen rare-family detection. Evaluate these statements against the tables rather than assuming a successful experiment.",
        "The established audit found duplicate/conflicting input groups, historical train/test overlap and encoded collisions after rare-category preprocessing. Raw feature grouping is preserved rather than changing the benchmark mid-experiment. No time/site/session identifiers are available for stronger grouping. Meta cross-fit bases see two thirds of each fitting role; their score distribution can differ from the final base fit. Known-family binary evaluation does not establish novel-attack detection, family classification, real-time capture feasibility or operational precision under realistic low attack prevalence. Broad hyperparameter searches, new features, probability calibration and live capture remain outside this phase.",
        "## Verification and artifacts",
        f"Protected pre-existing files checked: **{protected['files_checked']}**, changed: **{len(protected['changed'])}**. Includes original models, datasets, baseline research and existing application files. Large V2 models and prediction caches remain Git-ignored. No deployment, website edit, push or merge was performed. " + verification_note,
        "New implementation: `research/v2.py`, `research/v2_policy.py`, `research/v2_training.py`, `research/v2_reporting.py`, `research/V2.md`, `tests/test_v2_policy.py`. All other newly generated files are evidence under this report directory or ignored research caches. `artifact_manifest.json` records SHA-256 checksums for this run's reports, source, tests and cached experimental models/scores. `selected_freeze.json` is the pre-historical-evaluation snapshot.",
        "Reproduce with the sequential commands in [research/V2.md](../../research/V2.md). Original requirements-lock.txt supplies all dependencies; no new dependency or application configuration is needed.",
        "## References",
        "[scikit-learn stacking documentation](https://scikit-learn.org/1.6/modules/ensemble.html#stacking): train a combining estimator with out-of-fold predictions. [Threshold tuning documentation](https://scikit-learn.org/1.6/modules/classification_threshold.html): decision thresholds require validation separated from final evaluation."]
    junit = OUT / "regression_tests.xml"
    if junit.exists():
        suites = ET.parse(junit).getroot().findall("testsuite")
        totals = {k: sum(int(s.attrib.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
        summary.insert(-2, "Backend/research regression JUnit: " + ", ".join(f"{v} {k}" for k, v in totals.items()) + ". Frontend regression results are stored separately in `frontend_tests.txt`.")
    (OUT / "REPORT.md").write_text("\n\n".join(summary) + "\n", encoding="utf-8")
    source_files = [ROOT / "research" / p for p in ("v2.py", "v2_policy.py", "v2_training.py", "v2_reporting.py", "V2.md")]
    source_files.append(ROOT / "tests/test_v2_policy.py")
    paths = [p for p in OUT.rglob("*") if p.is_file() and p.name != "artifact_manifest.json"]
    paths += [p for p in CACHE.rglob("*") if p.is_file()] + source_files
    save(OUT / "artifact_manifest.json", {"created_utc": datetime.now(timezone.utc).isoformat(),
         "files_sha256": {str(p.relative_to(ROOT)).replace("\\", "/"): digest(p) for p in sorted(paths)},
         "scope": "V2 evidence and ignored experimental artifacts; original artifacts are separately protected."})
