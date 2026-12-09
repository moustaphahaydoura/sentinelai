# SentinelAI v1 baseline reproduction and fixed evaluation protocol

Measured on the restored original UNSW-NB15 partitions. This run reproduces and evaluates unchanged v1 architecture; it does not optimize or replace deployed models.

## Reproduction against preserved results

Compared **799** saved metric/threshold fields at absolute metric tolerance 1e-12, with exact confusion-count equality. **0 discrepancies** were observed. Both frozen full/held-out artifacts and separately fitted full/four family-excluded replicas were evaluated. Original Random Forest validation/test metrics were also rescored.

Frozen-versus-refit maximum official-test score differences: attack = 3.33e-16, anomaly = 0. Tiny floating-point differences are distinct from changed classification counts.

Every comparison, including discrepancies, is retained in [saved_comparisons.csv](saved_comparisons.csv). All partition/mode/detector metrics are in [reproduction_metrics.csv](reproduction_metrics.csv).

## Frozen v1: feature-disjoint historical test

| Mode | Detector | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Maximum | Random Forest | 83.06% | 75.54% | 99.57% | 85.90% | 34.73% | 23,187, 12,340, 163, 38,100 |
| Maximum | Isolation Forest | 72.82% | 86.52% | 56.38% | 68.27% | 9.46% | 32,165, 3,362, 16,692, 21,571 |
| Maximum | Hybrid | 79.90% | 72.18% | 99.65% | 83.72% | 41.37% | 20,829, 14,698, 133, 38,130 |
| Balanced | Random Forest | 86.44% | 80.04% | 98.39% | 88.27% | 26.42% | 26,140, 9,387, 616, 37,647 |
| Balanced | Isolation Forest | 60.25% | 92.06% | 25.55% | 40.00% | 2.37% | 34,684, 843, 28,486, 9,777 |
| Balanced | Hybrid | 85.35% | 78.68% | 98.42% | 87.45% | 28.73% | 25,321, 10,206, 606, 37,657 |
| Low false alarm | Random Forest | 91.45% | 92.19% | 91.25% | 91.72% | 8.33% | 32,569, 2,958, 3,348, 34,915 |
| Low false alarm | Isolation Forest | 58.40% | 95.11% | 20.84% | 34.19% | 1.15% | 35,117, 410, 30,290, 7,973 |
| Low false alarm | Hybrid | 90.91% | 91.21% | 91.26% | 91.24% | 9.47% | 32,161, 3,366, 3,343, 34,920 |

Confusion ordering is **[[TN, FP], [FN, TP]]**, actual rows and predicted columns. Review records enter the analyst queue but are excluded from binary positives, matching v1 research semantics.

![Confusion matrices](confusion_matrices.png)

## Nested grouped development evaluation

Five family-stratified outer feature-group folds cover each of 107,740 deduplicated development rows exactly once. Each outer training pool has a fixed 20%-of-groups inner threshold holdout. RF fitting/preprocessing uses inner fitting rows; IF fitting/preprocessing uses only their normal rows. Thresholds see only inner tuning labels and scores. The frozen architecture is not hyperparameter-tuned in this run.

| Mode | Detector | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Maximum | Random Forest | 92.74% | 89.08% | 98.02% | 93.33% | 12.94% | 45,178, 6,712, 1,107, 54,743 |
| Maximum | Isolation Forest | 57.47% | 82.84% | 22.66% | 35.58% | 5.05% | 49,268, 2,622, 43,195, 12,655 |
| Maximum | Hybrid | 90.75% | 85.98% | 98.16% | 91.67% | 17.23% | 42,950, 8,940, 1,027, 54,823 |
| Balanced | Random Forest | 93.28% | 91.67% | 95.74% | 93.66% | 9.36% | 47,032, 4,858, 2,379, 53,471 |
| Balanced | Isolation Forest | 50.88% | 78.79% | 7.18% | 13.16% | 2.08% | 50,811, 1,079, 51,841, 4,009 |
| Balanced | Hybrid | 92.35% | 90.07% | 95.80% | 92.84% | 11.37% | 45,990, 5,900, 2,347, 53,503 |
| Low false alarm | Random Forest | 90.20% | 97.66% | 83.08% | 89.78% | 2.14% | 50,780, 1,110, 9,452, 46,398 |
| Low false alarm | Isolation Forest | 49.49% | 85.39% | 3.10% | 5.98% | 0.57% | 51,594, 296, 54,120, 1,730 |
| Low false alarm | Hybrid | 89.95% | 97.06% | 83.12% | 89.55% | 2.71% | 50,485, 1,405, 9,427, 46,423 |

![Grouped CV trade-off](grouped_cv_tradeoff.png)

Fold mean and sample SD are descriptive variability estimates; the folds share training records and are not five independent experiments. Bootstrap intervals resample feature groups of fixed OOF predictions, conditional on these fits; they do not include full retraining uncertainty.

| Mode | Detector | F1 mean ± SD | Pooled F1 95% group interval | Pooled FPR 95% group interval |
| --- | --- | --- | --- | --- |
| Maximum | Random Forest | 0.9333 ± 0.0031 | 0.9317–0.9349 | 12.69%–13.21% |
| Maximum | Isolation Forest | 0.3550 ± 0.0323 | 0.3498–0.3620 | 4.88%–5.25% |
| Maximum | Hybrid | 0.9166 ± 0.0035 | 0.9146–0.9182 | 16.98%–17.57% |
| Balanced | Random Forest | 0.9366 ± 0.0033 | 0.9351–0.9383 | 9.11%–9.59% |
| Balanced | Isolation Forest | 0.1310 ± 0.0366 | 0.1273–0.1368 | 1.96%–2.22% |
| Balanced | Hybrid | 0.9284 ± 0.0036 | 0.9268–0.9301 | 11.16%–11.61% |
| Low false alarm | Random Forest | 0.8978 ± 0.0041 | 0.8958–0.8998 | 2.02%–2.26% |
| Low false alarm | Isolation Forest | 0.0598 ± 0.0263 | 0.0570–0.0635 | 0.51%–0.64% |
| Low false alarm | Hybrid | 0.8955 ± 0.0042 | 0.8935–0.8974 | 2.58%–2.86% |

## Duplicate records and leakage audit

| Check | Measured result |
| --- | --- |
| official training rows | 175341 |
| deduplicated rows | 107740 |
| exact cleaned row duplicates removed | 67601 |
| unique cleaned input groups | 101040 |
| training input duplicate rows beyond first | 74301 |
| conflicting binary groups | 229 |
| rows in conflicting binary groups | 940 |
| conflicting family groups | 1772 |
| test exact cleaned row duplicates beyond first | 26387 |
| test input duplicate rows beyond first | 28386 |
| official test rows with official training feature peer | 8542 |
| legacy random validation overlap rows | 1617 |
| v1 grouped validation overlap rows | 0 |
| strict test raw feature overlap rows | 0 |
| encoded validation rows with fitting peer | 342 |
| encoded strict test rows with fitting peer | 59 |

Neither target nor the dropped ID/sequence columns occurs in the model schema. Exact raw-feature overlap is prevented by grouping and the strict filter. Rare-category encoding can map different raw records to identical model inputs; representation overlap is reported separately and is not proof of target leakage. Near-duplicates, related sessions and time/site overlap cannot be fully audited from these endpoint/time-stripped partitions.

## Dataset bias and generalization

| Population | Rows | Normal | Attack | Attack prevalence |
| --- | --- | --- | --- | --- |
| raw_train | 175341 | 56000 | 119341 | 68.06% |
| dedup_train | 107740 | 51890 | 55850 | 51.84% |
| fitting | 86115 | 41648 | 44467 | 51.64% |
| validation | 21625 | 10242 | 11383 | 52.64% |
| official_test | 82332 | 37000 | 45332 | 55.06% |
| strict_test | 73790 | 35527 | 38263 | 51.85% |

The strict filter changes population composition. Random/grouped within-training estimates and test results are not interchangeable. Large validation-to-test changes indicate a generalization/distribution gap; this evidence alone cannot attribute the entire gap to overfitting. FPR is conditional on benign traffic, so its shift cannot be explained by attack prevalence alone.

| Feature | Fitting→strict KS distance | Fitting median | Strict median |
| --- | --- | --- | --- |
| ct_dst_sport_ltm | 0.2186 | 1 | 1 |
| ct_src_dport_ltm | 0.2101 | 1 | 1 |
| ct_srv_src | 0.2033 | 3 | 5 |
| sbytes | 0.2021 | 956 | 588 |
| ct_state_ttl | 0.2012 | 1 | 1 |
| dbytes | 0.1997 | 354 | 268 |
| dmean | 0.1992 | 76 | 45 |
| dload | 0.1963 | 7993 | 2960 |
| ct_srv_dst | 0.1953 | 3 | 5 |
| smean | 0.1840 | 82 | 65 |

Full descriptive shifts are in [numeric_distribution_shift.csv](numeric_distribution_shift.csv) and [categorical_distribution_shift.csv](categorical_distribution_shift.csv). No mass p-value claim or causal feature claim is made.

## False positives, missed attacks and incremental hybrid cost

| Mode | Attacks recovered beyond RF | Additional false alerts | Review queue records |
| --- | --- | --- | --- |
| Maximum | 30 | 2358 | 1433 |
| Balanced | 10 | 819 | 2347 |
| Low false alarm | 5 | 408 | 2603 |

Family rows below measure binary attack detection, not family classification:

| Family | Support | Misses | Recall |
| --- | --- | --- | --- |
| Fuzzers | 5801 | 535 | 90.78% |
| Exploits | 9330 | 52 | 99.44% |
| DoS | 2085 | 7 | 99.66% |
| Analysis | 552 | 4 | 99.28% |
| Reconnaissance | 2358 | 4 | 99.83% |
| Shellcode | 365 | 2 | 99.45% |
| Backdoor | 579 | 1 | 99.83% |
| Generic | 17149 | 1 | 99.99% |
| Worms | 44 | 0 | 100.00% |

Benign-service false-alert cohorts (at least 30 normal flows; all smaller cohorts remain in the CSV):

| Service | Normal flows | False positives | FPR |
| --- | --- | --- | --- |
| none | 25902 | 8859 | 34.20% |
| http | 4013 | 1040 | 25.92% |
| ftp | 758 | 304 | 40.11% |
| dns | 3068 | 1 | 0.03% |
| ftp-data | 949 | 0 | 0.00% |
| smtp | 635 | 0 | 0.00% |

Full cohorts and traceable test-row examples are in [error_cohorts.csv](error_cohorts.csv) and [error_examples.csv](error_examples.csv). Small cohorts should not drive feature selection.

## Features associated with incorrect predictions

Signed TreeSHAP was computed on 128 unique historical-test error/control flows (cap 16 per mode/cell). Maximum score reconstruction error: 6.88e-15. These are descriptive samples, not population-wide causal estimates.

![Error feature attributions](error_feature_attributions.png)

### Training-only development explanations

Outer fold 0 errors from official training only. Neither fitting nor threshold selection sees these outer rows. No official/strict test rows used.

The reconstructed unchanged baseline fold differs from its cached OOF scores by at most 0. TreeSHAP explains 48 outer-fold flows with maximum additive error 9.1e-15. No historical-test labels enter this explanation set.

One-fold descriptive samples support hypotheses; validate them across inner CV, not on historical tests.

Training-only RF FP:

| Feature | Mean signed SHAP | Sample n |
| --- | --- | --- |
| sttl | +0.0894 | 16 |
| dttl | +0.0640 | 16 |
| ct_state_ttl | +0.0459 | 16 |
| ackdat | +0.0169 | 16 |
| synack | +0.0113 | 16 |
| tcprtt | +0.0098 | 16 |

Training-only RF FN:

| Feature | Mean signed SHAP | Sample n |
| --- | --- | --- |
| ct_srv_dst | -0.0594 | 16 |
| smean | -0.0421 | 16 |
| ct_srv_src | -0.0400 | 16 |
| ct_dst_src_ltm | -0.0388 | 16 |
| sbytes | -0.0380 | 16 |
| service | -0.0199 | 16 |

Training-only IF FP reference sensitivity (non-additive, non-causal):

| Feature | Mean absolute score change | Sample n |
| --- | --- | --- |
| state | 0.02014 | 24 |
| proto | 0.01910 | 24 |
| sinpkt | 0.01883 | 24 |
| is_sm_ips_ports | 0.01586 | 24 |
| dur | 0.00969 | 24 |

Training-only IF FN reference sensitivity (non-additive, non-causal):

| Feature | Mean absolute score change | Sample n |
| --- | --- | --- |
| service | 0.01537 | 24 |
| sjit | 0.00685 | 24 |
| rate | 0.00601 | 24 |
| state | 0.00546 | 24 |
| dur | 0.00523 | 24 |

The remaining RF attribution tables describe the separate historical strict-test samples. Keep them distinct from training-only development evidence.

### Random Forest balanced FP

| Feature | Mean signed SHAP | Mean absolute SHAP | Sample n |
| --- | --- | --- | --- |
| sttl | +0.1155 | 0.1155 | 16 |
| ct_state_ttl | +0.0437 | 0.0437 | 16 |
| dttl | +0.0287 | 0.0391 | 16 |
| dload | +0.0171 | 0.0171 | 16 |
| synack | +0.0090 | 0.0136 | 16 |
| sload | +0.0077 | 0.0095 | 16 |

### Random Forest balanced FN

| Feature | Mean signed SHAP | Mean absolute SHAP | Sample n |
| --- | --- | --- | --- |
| ct_srv_dst | -0.0524 | 0.0636 | 16 |
| sbytes | -0.0369 | 0.0369 | 16 |
| smean | -0.0290 | 0.0307 | 16 |
| ct_srv_src | -0.0247 | 0.0368 | 16 |
| ct_dst_src_ltm | -0.0187 | 0.0337 | 16 |
| proto | -0.0179 | 0.0181 | 16 |

### Random Forest low FP

| Feature | Mean signed SHAP | Mean absolute SHAP | Sample n |
| --- | --- | --- | --- |
| sttl | +0.1170 | 0.1170 | 16 |
| ct_state_ttl | +0.0442 | 0.0442 | 16 |
| dttl | +0.0366 | 0.0425 | 16 |
| dload | +0.0222 | 0.0222 | 16 |
| ackdat | +0.0169 | 0.0172 | 16 |
| tcprtt | +0.0153 | 0.0153 | 16 |

### Random Forest low FN

| Feature | Mean signed SHAP | Mean absolute SHAP | Sample n |
| --- | --- | --- | --- |
| ct_srv_dst | -0.0353 | 0.0468 | 16 |
| ct_srv_src | -0.0249 | 0.0261 | 16 |
| service | -0.0112 | 0.0132 | 16 |
| proto | -0.0087 | 0.0120 | 16 |
| sloss | -0.0084 | 0.0131 | 16 |
| swin | -0.0061 | 0.0094 | 16 |

### Isolation Forest error sensitivity

This measures changes in actual -score_samples after replacing one input with its normal-fitting median/mode. It is not SHAP, not additive, and not a causal or valid-flow counterfactual; dependent derived inputs can become inconsistent.

FP sensitivity:

| Feature | Mean score reduction at reference | Mean absolute change | Sample n |
| --- | --- | --- | --- |
| state | +0.01763 | 0.01765 | 24 |
| dwin | +0.01147 | 0.01147 | 24 |
| dbytes | +0.01124 | 0.01124 | 24 |
| ct_dst_sport_ltm | +0.01020 | 0.01020 | 24 |
| proto | +0.00999 | 0.00999 | 24 |
| ct_state_ttl | +0.00762 | 0.00833 | 24 |

FN sensitivity:

| Feature | Mean score reduction at reference | Mean absolute change | Sample n |
| --- | --- | --- | --- |
| service | +0.01941 | 0.01941 | 24 |
| ct_dst_sport_ltm | +0.00963 | 0.00963 | 24 |
| dur | -0.00567 | 0.00673 | 24 |
| proto | -0.00058 | 0.00639 | 24 |
| dttl | +0.00473 | 0.00567 | 24 |
| rate | -0.00433 | 0.00518 | 24 |

## Inference time

| Timed segment | Mean ms | Median ms | p95 ms |
| --- | --- | --- | --- |
| rf_transform_and_model | 62.747 | 61.825 | 87.896 |
| if_transform_and_model | 45.979 | 42.703 | 76.804 |
| hybrid_full | 115.476 | 109.786 | 165.129 |

Warmed full-partition batch inference: median **0.06744 ms/flow**, three repetitions of 73,790 flows. Per-flow and batch timing differ substantially and must not be substituted for one another.

Same loaded full-profile v1. RF n_jobs=1 like deployed Engine. Hybrid includes one-row DataFrame/schema, both transforms/models, OR decision and TTL rule. Excludes XAI, SQLite, HTTP, capture and rendering. RF/IF segments exclude shared DataFrame construction.

Hardware, OS, timing workload and measured scope differ. Timing need not reproduce historical values and is not an optimization gain.

## Fixed protocol for future v2 comparisons

Protocol fingerprint: `faf0e71d012f579436114108abe17a96387a4e6112cc0e899904329fb96bc8d3`. Split membership fingerprint: `7a43641f3dc672968b1f923b40b5fe9d9d2ec1e16a315cd820472cf59b274e33`.

1. Reuse the exact dataset hashes, cleaned row order and persisted outer/inner memberships. Never move identical feature groups between roles.

2. Use grouped inner CV inside each fitting role for candidate selection. Fit optional calibration from fitting-only OOF scores. Select thresholds using the reserved inner tuning role. Fit neither preprocessing nor detectors on outer evaluation rows.

The unchanged v1 threshold selector defines the reference. A v2 candidate may pre-register a different fusion/threshold procedure inside the same training-only roles and budgets; its procedure and selected operating points must be captured in the frozen candidate configuration.

3. Report all five outer folds and pooled OOF predictions. Primary comparison is Low-mode recall subject to observed outer FPR ≤3%; if no candidate meets this budget, report none feasible. Also report Balanced F1, Maximum recall, family recall, confusion counts, incremental TP/FP and timing.

4. Freeze configuration, code/artifact hashes and thresholds before accessing historical official/strict test labels for a v2 candidate. Log candidate/evaluation accesses; do not revise a candidate in response to those results.

The implemented `research.freeze` CLI snapshots configuration, thresholds, selection evidence and model hashes, verifies unchanged inputs, and records test accesses. It provides provenance/change control; it is not a data-access sandbox or proof that no person inspected tests.

5. The original v1 full split remains the fixed final fit/tune role for post-freeze historical comparisons. A different final refit/calibration scheme requires a separately registered protocol; tuning labels cannot silently be moved into final fitting.

6. Official and strict test populations have already informed this project, including this diagnostic report. They remain historical benchmarks, not newly untouched confirmatory data. Independent authorized time/site data are required for a genuinely new final-validation claim.

Persisted memberships and row-level predictions/replicas live under the Git-ignored data/processed run folder. The protocol and code remain reproducible and auditable without committing the datasets or replicas.

## Readiness and remaining limitations

Ready to develop v2 in isolation: baseline artifacts and retraining have been checked, grouped roles are fixed, metrics and timings are measured, and error diagnostics identify concrete weaknesses. This phase did not optimize or replace deployed models. Readiness does not establish that v2 will improve both errors or generalize to a campus network.

Remaining limitations: one fixed five-fold design (not repeated-seed CV), exact-feature grouping rather than session/time/site grouping, historically exposed test data, limited descriptive explanation samples, and no real packet-capture or operational alert-budget validation. If representation-aware or stricter grouping is adopted, register it as a separate sensitivity protocol and refit both v1 and v2 under its memberships; do not silently change this baseline.

Original tracked files, including pre-existing uncommitted edits, are checked against their actual starting bytes. No push, merge, or deployment was performed.

## Reproduction commands

From the repository root, use the separate research interpreter:

```powershell
& ..\..\work\sentinel-research-venv\Scripts\python.exe -m pytest -q tests/test_baseline_protocol.py
& ..\..\work\sentinel-research-venv\Scripts\python.exe -u -m research.baseline --phase all
```

Phases are checkpointed. To repeat from fresh data/fit caches, choose a new research run name in a separate research copy; do not overwrite the frozen result directory or original release. Cache pickles are trusted locally generated files only.

## Evidence inventory

[protocol.json](protocol.json) · [split_summary.json](split_summary.json) · [environment.json](environment.json) · [reproduction.json](reproduction.json) · [cross_validation.json](cross_validation.json) · [diagnostics.json](diagnostics.json) · [inference_timing.json](inference_timing.json) · [preservation.json](preservation.json)

## Protocol implementation checks

JUnit evidence: **14 tests**, 0 failures, 0 errors, 0 skipped. Tests cover group isolation, deterministic memberships, threshold-role separation, altered outer labels, metric orientation, bootstrap reproducibility, protected output paths, dataset integrity guards, artifact freeze and test-access logging. [JUnit record](protocol_tests.xml)
