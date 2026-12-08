# SentinelAI targeted RF / XGBoost / IF optimization — 7 December 2026

**Development-only research. No historical test re-evaluation and no deployment changes.** All V1/V2 models, previous research, website and launch files are preserved. The prior 54.40% historical Fuzzer recall is context; this run does not claim to have improved that historical result.

Highest Low-mode development recall among main detectors satisfying pooled FPR≤3%: **rf_if_base_cond**. This ranking is development evidence, not an integration approval or independent confirmation.

Highest Low-mode recall among the fixed feature ablations satisfying that ceiling: **rf_drop_timing**. Ablations are registered comparisons, not fitting-only-selected feature configurations. Treat any winner as a hypothesis for nested feature selection and independent validation.

| Candidate vs retuned baseline RF | Δ false alerts | Δ misses | Δ FPR (pp) | Δ recall (pp) |
| --- | --- | --- | --- | --- |
| rf_optimized | +10 | -233 | +0.019 | +0.417 |
| xgb_optimized | +44 | +81 | +0.085 | -0.145 |
| rf_if_opt_cond | +20 | -238 | +0.039 | +0.426 |

## Measured outcomes and recommendation

**The fixed timing-feature ablation is the most promising research result; the optimized anomaly branch is not justified for immediate alerts. Keep the website and deployed models unchanged.** Feature removal still needs fitting-only feature selection and independent validation before an integration decision.

RF tuning changes Low misses from 8,989 to 8,756, with false alerts 1,210 to 1,220. Matched-3%-FPR interpolated recall improves from 85.95% to 86.20%. Original settings win three fitting-only searches; the leaf2/feature-subsampled/bootstrap-subsampled variant wins two. The deeper, strongly regularized, class-balanced and Fuzzer-weighted configurations did not win those registered searches; this is not proof that every alternative setting would fail.

Dropping timing/rate features yields Low recall 85.33%, FPR 2.36%, F1 91.01%, 1,224 false alerts and 8,191 misses. That is 798 fewer misses and 14 additional false alerts versus retuned RF, with Fuzzer recall 55.93% versus 52.02%. At matched 3% FPR its interpolated recall is 87.26%; at matched 90% recall its FPR is 4.10% versus 4.63%. Every recorded family has equal or higher pooled Low recall in this ablation, though that does not establish uniform site/time robustness.

Dropping TTL does not improve aggregate Low detection in this run, despite strong permutation reliance; retaining only TTL detects just 24.40% of all attacks and 0.27% of Fuzzers at its calibrated Low point. Removing volume or connection counts substantially hurts recall. High feature importance therefore does not establish that deleting that feature group will improve discrimination.

Depth6 XGBoost wins all fitting-only XGBoost searches but does not beat RF at the primary Low point: 1,254 false alerts and 9,070 misses, matched-3%-FPR recall 85.79%. At 95% recall its interpolated FPR is 8.27%, slightly below RF's 8.49%; the comparison depends on operating point. Use measured latency below rather than assuming a speed benefit.

Service-specific normal-only IF improves standalone Low recall from 10.26% to 21.01% while FPR changes from 2.57% to 2.47%. Its Fuzzer recall falls from 4.93% to 4.53%; the aggregate gain does not fix the difficult family. Protocol-specific IF reaches only 5.04% recall at 2.70% FPR and is unsuccessful as a standalone detector.

Conditional optimized IF rescues 52 attacks but loses 47 others, adding only five net detections with ten net additional false alerts over optimized RF at Low. Original IF with the same optimized RF adds 21 detections and five false alerts without those lost detections. Joint OR disables the IF alert branch in all five Low policies and reproduces RF decisions. These results do not support replacing RF alerts with the optimized IF or claiming new-attack detection.

The service-specific IF has a more useful experimental investigation role: at the registered 0.5% normal-calibration queue rule, it catches 52 RF-missed attack flows and queues 249 normal flows, versus 25 attacks and 295 normal flows for original IF. This is a modest additional investigation signal. It does not erase immediate misses, establish real-world queue precision, or justify automatic response; a workload budget and independent validation are still needed.

Next research step: preregister timing/feature selection within the fitting-only parameter search, check reduced-representation/session/time independence, and validate one frozen candidate on independent data with a realistic alert budget. Do not choose further parameters by repeatedly reopening historical results. No historical re-evaluation was performed here.

## Methods and selection boundaries

Reuse the fixed 107,740-row development order, all five outer group folds and their original fit/tune/evaluation roles. Within each fitting role, use three family-stratified grouped validation folds. Each inner training pool reserves 20% groups for calibration. Fit preprocessing and models on inner training only, choose cutoffs on inner calibration only, rank parameters on inner validation only. Outer tuning/evaluation groups are excluded. Refit selected parameters on the outer fitting role, calibrate thresholds on outer tuning and measure outer evaluation. Selected parameters can differ between outer folds; this evaluates an optimization procedure, not one final production model.

The registered grids contain six RF, three XGBoost and nine IF configurations. RF explores depth, tree count, feature subsampling, leaf size, bootstrap sample fraction, pruning, class balance and fitting-only Fuzzer weighting. XGBoost explores depth, shrinkage, child weight and L1/L2 regularization, using fixed trees and CPU hist without outer early stopping. Both algorithms share the exact rows and V1 encoding. Search counts and compute budgets are not equal; no exhaustive or compute-budget-matched optimization claim is made.

Low uses a 2.5% calibration FPR margin against the fixed 3% evaluation ceiling; Balanced maximizes calibration F1; Maximum uses an 18% calibration ceiling. All candidates receive the same operating criteria. Original V1 and conditional V2 development results are copied from preserved development evidence only. Retuned RF reference counts reproduce exactly.

Scalar policies share the V2 comparison helper and its legacy field labels (`rf_retuned`, `attack`, `RF_score`), including when applied to XGBoost or IF. These are comparator metadata, not detector identity. policy_semantics.json records the actual score space by candidate alias; IF ranks must not be presented as attack probabilities. The experimental format needs an explicit typed wrapper before any application integration.

IF fits only normal inner training rows. Separate inner selections target standalone detection and conditional complementarity to baseline RF. IF grids cover tree count, max samples, feature subsampling and behavioral/no-TTL subsets. Protocol/service local models require ≥400 normal training rows (at most eight contexts); per-context normal calibration ranks require ≥100 reference rows, otherwise global fallback. These ranks are not attack probabilities. Contamination changes an unused offset when scoring with score_samples and is not a meaningful optimization knob here.

For small supported local contexts, scikit-learn caps max_samples at the available normal training count; warnings during fitting record this expected behavior. It does not draw nonexistent rows. Context-specific empirical ranks have coarser tail resolution when calibration references are small.

IF estimator fitting is normal-only, but parameter and threshold selection use known binary development labels. This is not a fully label-free selection pipeline and does not establish zero-day generalization.

Protocol `faf0e71d012f579436114108abe17a96387a4e6112cc0e899904329fb96bc8d3`; split digest `7a43641f3dc672968b1f923b40b5fe9d9d2ec1e16a315cd820472cf59b274e33`; recipe `8b68aa78cdbd3a1d6719324e7c80bdf8f7875b4fe9253b70c5ea39cc2499857e`. Sources and search rules were hashed before fitting. No historical predictions or test labels enter this workflow; old artifacts are hashed only as opaque bytes for preservation.

## Main detector results

Confusions are [[TN, FP], [FN, TP]]. All headline FP/FN refer to immediate alerts.

| Mode | Candidate | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| low | rf_base | 90.53% | 97.48% | 83.91% | 90.19% | 2.33% | 50,680, 1,210, 8,989, 46,861 |
| low | v1_hybrid | 89.95% | 97.06% | 83.12% | 89.55% | 2.71% | 50,485, 1,405, 9,427, 46,423 |
| low | v2_conditional | 90.55% | 97.47% | 83.95% | 90.21% | 2.34% | 50,675, 1,215, 8,965, 46,885 |
| low | rf_optimized | 90.74% | 97.47% | 84.32% | 90.42% | 2.35% | 50,670, 1,220, 8,756, 47,094 |
| low | xgb_optimized | 90.42% | 97.39% | 83.76% | 90.06% | 2.42% | 50,636, 1,254, 9,070, 46,780 |
| low | rf_if_base_cond | 90.76% | 97.47% | 84.36% | 90.44% | 2.36% | 50,665, 1,225, 8,735, 47,115 |
| low | rf_if_opt_cond | 90.74% | 97.45% | 84.33% | 90.42% | 2.37% | 50,660, 1,230, 8,751, 47,099 |
| low | rf_if_opt_or | 90.74% | 97.47% | 84.32% | 90.42% | 2.35% | 50,670, 1,220, 8,756, 47,094 |
| balanced | rf_base | 93.26% | 91.70% | 95.65% | 93.64% | 9.31% | 47,057, 4,833, 2,429, 53,421 |
| balanced | v1_hybrid | 92.35% | 90.07% | 95.80% | 92.84% | 11.37% | 45,990, 5,900, 2,347, 53,503 |
| balanced | v2_conditional | 93.27% | 91.67% | 95.71% | 93.65% | 9.36% | 47,035, 4,855, 2,398, 53,452 |
| balanced | rf_optimized | 93.33% | 91.70% | 95.81% | 93.71% | 9.34% | 47,044, 4,846, 2,338, 53,512 |
| balanced | xgb_optimized | 93.34% | 91.65% | 95.89% | 93.72% | 9.40% | 47,014, 4,876, 2,296, 53,554 |
| balanced | rf_if_base_cond | 93.35% | 91.85% | 95.67% | 93.72% | 9.14% | 47,149, 4,741, 2,420, 53,430 |
| balanced | rf_if_opt_cond | 93.33% | 91.68% | 95.82% | 93.71% | 9.36% | 47,034, 4,856, 2,333, 53,517 |
| balanced | rf_if_opt_or | 93.33% | 91.70% | 95.81% | 93.71% | 9.34% | 47,044, 4,846, 2,338, 53,512 |
| maximum | rf_base | 91.29% | 85.82% | 99.67% | 92.23% | 17.73% | 42,689, 9,201, 183, 55,667 |
| maximum | v1_hybrid | 90.75% | 85.98% | 98.16% | 91.67% | 17.23% | 42,950, 8,940, 1,027, 54,823 |
| maximum | v2_conditional | 91.29% | 85.82% | 99.66% | 92.22% | 17.72% | 42,693, 9,197, 189, 55,661 |
| maximum | rf_optimized | 91.27% | 85.78% | 99.68% | 92.21% | 17.79% | 42,657, 9,233, 176, 55,674 |
| maximum | xgb_optimized | 91.22% | 85.75% | 99.61% | 92.16% | 17.81% | 42,649, 9,241, 220, 55,630 |
| maximum | rf_if_base_cond | 91.26% | 85.77% | 99.67% | 92.20% | 17.80% | 42,653, 9,237, 182, 55,668 |
| maximum | rf_if_opt_cond | 91.25% | 85.75% | 99.69% | 92.20% | 17.83% | 42,640, 9,250, 174, 55,676 |
| maximum | rf_if_opt_or | 91.27% | 85.78% | 99.68% | 92.21% | 17.79% | 42,657, 9,233, 176, 55,674 |

![Development detector comparison](development_comparison.png)

## Equivalent false-positive rates and recall

Descriptive interpolation of nondominated outer operating points from tuning-frozen policies. Values represent expected randomized mixtures, not measured integer confusions, exact deployable cutoffs or test-tuned thresholds. V1/V2 references here have three original modes; fully retuned RF is the strong comparator.

| Candidate | Recall @1% FPR | Recall @3% FPR | Recall @5% FPR | FPR @90% recall | FPR @95% recall | FPR @98% recall |
| --- | --- | --- | --- | --- | --- | --- |
| rf_base | 77.01% | 85.95% | 90.57% | 4.63% | 8.49% | 12.92% |
| v1_hybrid | 30.70% | 83.55% | 86.48% | 7.41% | 10.83% | 16.83% |
| v2_conditional | 35.85% | 85.05% | 88.40% | 5.95% | 8.93% | 14.21% |
| rf_optimized | 77.29% | 86.20% | 90.71% | 4.56% | 8.34% | 12.74% |
| xgb_optimized | 76.99% | 85.79% | 90.33% | 4.80% | 8.27% | 12.79% |
| rf_if_base_cond | 77.29% | 86.17% | 90.69% | 4.57% | 8.33% | 12.80% |
| rf_if_opt_cond | 77.24% | 86.15% | 90.71% | 4.57% | 8.31% | 12.79% |
| rf_if_opt_or | 77.29% | 86.20% | 90.71% | 4.56% | 8.34% | 12.74% |
| rf_drop_ttl | 76.77% | 85.88% | 90.45% | 4.70% | 8.56% | 12.96% |
| rf_drop_timing | 78.41% | 87.26% | 91.57% | 4.10% | 7.60% | 12.43% |
| if_base_retuned | 4.74% | 12.57% | 22.39% | 60.60% | 66.40% | 70.32% |
| if_optimized | 17.97% | 22.10% | 30.03% | 50.20% | 60.62% | 68.28% |
| if_protocol | 2.18% | 6.25% | 21.77% | 54.75% | 64.28% | 69.59% |
| if_service | 17.97% | 22.10% | 30.03% | 50.20% | 60.62% | 68.28% |

Inner-reference-matched policies are also provided in metrics.csv: `match_rf_low_fpr`, `match_rf_low_recall` and Balanced equivalents. Their actual outer rates can differ from their inner targets. The full registered budget/recall ladder is retained for every new candidate.

| Candidate | Calibration reference | Actual outer FPR | Actual outer recall | FP | FN |
| --- | --- | --- | --- | --- | --- |
| rf_optimized | match_rf_low_fpr | 2.35% | 84.30% | 1218 | 8768 |
| rf_optimized | match_rf_low_recall | 2.25% | 83.93% | 1169 | 8974 |
| xgb_optimized | match_rf_low_fpr | 2.42% | 83.76% | 1254 | 9071 |
| xgb_optimized | match_rf_low_recall | 2.48% | 83.94% | 1285 | 8967 |
| rf_if_opt_cond | match_rf_low_fpr | 2.36% | 84.32% | 1227 | 8757 |
| rf_if_opt_cond | match_rf_low_recall | 2.26% | 83.94% | 1172 | 8969 |

## Fuzzer diagnosis and family coverage

The retuned baseline RF misses **7,748 of 16,150 development Fuzzers**, recall **52.02%**. Of all Fuzzer rows, **228** share the full cleaned 40-input vector with a normal row. Such conflicts limit perfect discrimination, but explain only part of the failures.

Source TTL254 contains 16,093 of 16,150 development Fuzzers, 9,988 normal rows and 1,102 of 1,210 baseline false alerts. Fuzzer true positives, Fuzzer misses and normal false positives share median TTL tuple (254,252,1) for (sttl,dttl,ct_state_ttl). Broad TTL separation distinguishes many easy normal flows (median 31,29,0) but does not resolve these hard mixed-background cases. These associations do not prove a causal failure or real-network generalization.

| Feature | Slice | Fuzzers | Fuzzer misses | Fuzzer recall | Normal | False alerts |
| --- | --- | --- | --- | --- | --- | --- |
| service | none | 14728 | 7076 | 51.96% | 32776 | 959 |
| proto | tcp | 10979 | 5793 | 47.24% | 38165 | 890 |
| state | fin | 10976 | 5793 | 47.22% | 36508 | 888 |
| proto | udp | 3899 | 1946 | 50.09% | 13000 | 313 |
| state | int | 5010 | 1945 | 61.18% | 2765 | 316 |
| service | ftp | 526 | 411 | 21.86% | 1213 | 47 |
| service | http | 794 | 261 | 67.13% | 5176 | 183 |
| state | req | 133 | 10 | 92.48% | 650 | 3 |
| proto | ospf | 133 | 0 | 100.00% | 61 | 0 |
| proto | unas | 408 | 0 | 100.00% | 0 | 0 |
| service | dns | 102 | 0 | 100.00% | 7309 | 1 |

| Cell | Feature | Q25 | Median | Q75 |
| --- | --- | --- | --- | --- |
| Fuzzer_FN | spkts | 4 | 10 | 12 |
| Fuzzer_FN | dbytes | 0 | 268 | 354 |
| Fuzzer_FN | dur | 0.1627 | 0.6028 | 0.9597 |
| Fuzzer_FN | rate | 20.83 | 30.85 | 123.5 |
| Fuzzer_TP | spkts | 2 | 12 | 12 |
| Fuzzer_TP | dbytes | 0 | 354 | 754 |
| Fuzzer_TP | dur | 9e-06 | 0.6684 | 1.262 |
| Fuzzer_TP | rate | 17.75 | 33.17 | 1.111e+05 |
| Normal_FP | spkts | 2 | 10 | 12 |
| Normal_FP | dbytes | 0 | 354 | 768 |
| Normal_FP | dur | 1.1e-05 | 0.8434 | 1.455 |
| Normal_FP | rate | 15.76 | 27.23 | 9.091e+04 |
| Normal_TN | spkts | 4 | 14 | 48 |
| Normal_TN | dbytes | 268 | 1644 | 1.017e+04 |
| Normal_TN | dur | 0.004399 | 0.04428 | 0.6359 |
| Normal_TN | rate | 43.12 | 1540 | 3205 |

The low false-alert cutoff trades recall in ambiguous backgrounds for fewer normal alerts. FTP Fuzzers are particularly weak in baseline development, while TCP/FIN accounts for most Fuzzer misses by volume. Full protocol/service/TTL/quartile slices and numeric distributions are saved separately; quartiles and TTL-context references come only from the corresponding fitting role.

| Candidate | Operating mode | Global FPR | Fuzzer recall |
| --- | --- | --- | --- |
| rf_base | low | 2.33% | 52.02% |
| rf_base | balanced | 9.31% | 87.05% |
| rf_base | maximum | 17.73% | 99.04% |
| rf_optimized | low | 2.35% | 53.21% |
| rf_optimized | balanced | 9.34% | 87.54% |
| rf_optimized | maximum | 17.79% | 99.08% |
| xgb_optimized | low | 2.42% | 51.09% |
| xgb_optimized | balanced | 9.40% | 87.68% |
| xgb_optimized | maximum | 17.81% | 98.97% |
| rf_drop_timing | low | 2.36% | 55.93% |
| rf_drop_timing | balanced | 8.28% | 86.73% |
| rf_drop_timing | maximum | 17.71% | 99.34% |

Baseline Fuzzer recall is 52.02% at Low, 87.05% at Balanced and 99.04% at Maximum, using the same fitted forest in each outer fold. This is a decision-threshold tradeoff on development data, not an improvement in learned discrimination. Lowering cutoffs can recover Fuzzers but must be judged at equivalent FPR/recall; larger model capacity or family weights alone do not remove that tradeoff.

| Recorded attack family | Support | rf_base | rf_optimized | xgb_optimized | rf_drop_ttl | rf_drop_timing | rf_if_opt_cond |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Analysis | 1594 | 79.23% | 79.36% | 80.30% | 79.42% | 79.36% | 79.55% |
| Backdoor | 1535 | 99.02% | 99.15% | 99.54% | 98.89% | 99.48% | 99.15% |
| DoS | 3806 | 97.24% | 97.35% | 97.40% | 96.93% | 97.69% | 97.40% |
| Exploits | 19844 | 96.84% | 96.93% | 96.78% | 96.69% | 97.34% | 96.93% |
| Fuzzers | 16150 | 52.02% | 53.21% | 51.09% | 52.11% | 55.93% | 53.23% |
| Generic | 4181 | 99.33% | 99.31% | 99.50% | 99.12% | 99.52% | 99.31% |
| Reconnaissance | 7522 | 99.04% | 99.11% | 99.63% | 98.99% | 99.26% | 99.10% |
| Shellcode | 1091 | 94.32% | 95.23% | 94.13% | 93.86% | 95.78% | 95.23% |
| Worms | 127 | 100.00% | 100.00% | 100.00% | 99.21% | 100.00% | 100.00% |

These are binary detection recalls by recorded family, not attack-family predictions. Rare families have limited support. Report changes in all families rather than only Fuzzers.

## Feature-group ablations and TTL reliance

Each fixed ablation uses the original RF200/depth20 recipe, so it isolates a feature group rather than combining a group change with a new tuned model. Six disjoint groups cover all40 inputs. Thresholds are recalibrated on tuning rows. Original memberships remain fixed; new reduced-feature peer collisions are explicitly recorded in each fold JSON and can make reduced representations optimistic.

Removing inputs also changes encoded dimensionality and the default sqrt feature-bagging count. These are pipeline ablations, not pure causal estimates of one feature group's information. A constant feature-bagging sensitivity analysis would be a separate registered follow-up.

| Mode | Candidate | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| low | rf_base | 90.53% | 97.48% | 83.91% | 90.19% | 2.33% | 50,680, 1,210, 8,989, 46,861 |
| low | rf_drop_ttl | 90.49% | 97.47% | 83.83% | 90.14% | 2.34% | 50,677, 1,213, 9,033, 46,817 |
| low | rf_drop_context_counts | 88.47% | 97.24% | 80.02% | 87.79% | 2.44% | 50,622, 1,268, 11,158, 44,692 |
| low | rf_drop_volume | 87.50% | 97.35% | 78.02% | 86.62% | 2.29% | 50,702, 1,188, 12,276, 43,574 |
| low | rf_drop_timing | 91.26% | 97.50% | 85.33% | 91.01% | 2.36% | 50,666, 1,224, 8,191, 47,659 |
| low | rf_drop_categorical | 90.33% | 97.54% | 83.46% | 89.95% | 2.27% | 50,712, 1,178, 9,238, 46,612 |
| low | rf_drop_application | 90.45% | 97.51% | 83.71% | 90.09% | 2.30% | 50,697, 1,193, 9,098, 46,752 |
| low | rf_ttl_only | 59.85% | 92.92% | 24.40% | 38.65% | 2.00% | 50,851, 1,039, 42,222, 13,628 |
| balanced | rf_base | 93.26% | 91.70% | 95.65% | 93.64% | 9.31% | 47,057, 4,833, 2,429, 53,421 |
| balanced | rf_drop_ttl | 93.29% | 92.03% | 95.31% | 93.64% | 8.89% | 47,277, 4,613, 2,617, 53,233 |
| balanced | rf_drop_context_counts | 91.96% | 89.26% | 96.04% | 92.53% | 12.44% | 45,437, 6,453, 2,212, 53,638 |
| balanced | rf_drop_volume | 92.22% | 89.64% | 96.11% | 92.76% | 11.96% | 45,685, 6,205, 2,173, 53,677 |
| balanced | rf_drop_timing | 93.69% | 92.54% | 95.52% | 94.01% | 8.28% | 47,591, 4,299, 2,503, 53,347 |
| balanced | rf_drop_categorical | 93.29% | 91.72% | 95.70% | 93.66% | 9.30% | 47,062, 4,828, 2,404, 53,446 |
| balanced | rf_drop_application | 93.19% | 91.41% | 95.86% | 93.58% | 9.69% | 46,862, 5,028, 2,312, 53,538 |
| balanced | rf_ttl_only | 89.81% | 84.13% | 99.03% | 90.97% | 20.11% | 41,454, 10,436, 540, 55,310 |

| Ablation | Input features | Outer rows with reduced-input peer in fitting role |
| --- | --- | --- |
| rf_drop_ttl | 37 | 3 |
| rf_drop_context_counts | 33 | 16741 |
| rf_drop_volume | 28 | 3170 |
| rf_drop_timing | 31 | 620 |
| rf_drop_categorical | 37 | 2421 |
| rf_drop_application | 34 | 0 |
| rf_ttl_only | 3 | 107736 |

A reduced-input peer is an exact match after removing a feature group. A promising ablation still needs regrouping sensitivity or independent time/site validation before claiming robustness; its recorded raw40-feature grouping does not guarantee independence in every reduced representation.

| Ablation | Candidate | Rows without reduced-input fitting peer | False alerts | Misses | Fuzzer recall |
| --- | --- | --- | --- | --- | --- |
| drop_timing | rf_base | 107120 | 1210 | 8989 | 52.02% |
| drop_timing | rf_drop_timing | 107120 | 1224 | 8191 | 55.93% |
| drop_ttl | rf_base | 107737 | 1210 | 8989 | 52.02% |
| drop_ttl | rf_drop_ttl | 107737 | 1213 | 9033 | 52.11% |
| ttl_only | rf_base | 4 | 1 | 0 | N/A |
| ttl_only | rf_ttl_only | 4 | 0 | 1 | N/A |

The no-peer strata compare models on the same rows for each ablation and help assess whether exact reduced-input matches explain gains. They remain descriptive development subsets; very small TTL-only no-peer strata do not support generalization claims.

| Permuted group | Mean ΔFPR (pp) | Mean Δrecall (pp) | Mean ΔF1 (pp) | Mean ΔFuzzer recall (pp) |
| --- | --- | --- | --- | --- |
| application | -0.013 | -0.454 | -0.263 | -0.291 |
| categorical | +0.179 | -16.832 | -11.004 | -10.066 |
| context_counts | +5.152 | -7.262 | -6.700 | +9.197 |
| timing | -0.998 | -27.370 | -18.563 | -27.729 |
| ttl | +16.235 | -35.149 | -31.431 | -24.052 |
| volume | +4.563 | -29.994 | -22.964 | -16.770 |

![Feature sensitivity](feature_group_sensitivity.png)

Permutation jointly shuffles each group's columns using a fixed seed, retaining its internal tuple but breaking cross-group relationships. It stresses a fixed model/cutoff, not a realistic network intervention. Impurity importance is a biased training diagnostic, especially with correlated/high-cardinality features. TreeSHAP explains 10 seeded fold0 examples in each error/control cell; signed group sums, sample membership and additivity error are in error_group_shap.csv and error_shap.json. Neither explanation is causal or a population estimate.

| Sampled cell | Feature group | Mean signed SHAP score contribution |
| --- | --- | --- |
| Fuzzer_FN | application | -0.0047 |
| Fuzzer_FN | categorical | -0.0295 |
| Fuzzer_FN | context_counts | -0.1053 |
| Fuzzer_FN | timing | +0.0203 |
| Fuzzer_FN | ttl | +0.1884 |
| Fuzzer_FN | volume | -0.0579 |
| Fuzzer_TP | application | -0.0024 |
| Fuzzer_TP | categorical | -0.0122 |
| Fuzzer_TP | context_counts | -0.0049 |
| Fuzzer_TP | timing | +0.0790 |
| Fuzzer_TP | ttl | +0.2149 |
| Fuzzer_TP | volume | +0.0665 |
| Normal_FP | application | +0.0001 |
| Normal_FP | categorical | +0.0026 |
| Normal_FP | context_counts | +0.0603 |
| Normal_FP | timing | +0.0692 |
| Normal_FP | ttl | +0.2041 |
| Normal_FP | volume | +0.0447 |
| Normal_TN | application | -0.0029 |
| Normal_TN | categorical | -0.0310 |
| Normal_TN | context_counts | -0.0626 |
| Normal_TN | timing | -0.0910 |
| Normal_TN | ttl | -0.1771 |
| Normal_TN | volume | -0.0771 |

In these sampled misses TTL contributes positively (+0.1884 mean), as it does in detected Fuzzers (+0.2149). Connection-count contributions are more negative in misses (-0.1053 vs -0.0049), and volume contributions differ (-0.0579 vs +0.0665). Thus the model relies on TTL broadly, but missing Fuzzers cannot be attributed solely to a negative TTL effect. The samples are small, descriptive and specific to this RF/cutoff.

## Optimized IF, protocol/service models and incremental value

| Mode | Candidate | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| low | if_base_retuned | 52.25% | 81.14% | 10.26% | 18.22% | 2.57% | 50,557, 1,333, 50,117, 5,733 |
| low | if_optimized | 57.86% | 90.16% | 21.01% | 34.08% | 2.47% | 50,609, 1,281, 44,117, 11,733 |
| low | if_complement | 53.64% | 84.31% | 12.98% | 22.49% | 2.60% | 50,541, 1,349, 48,603, 7,247 |
| low | if_protocol | 49.47% | 66.74% | 5.04% | 9.37% | 2.70% | 50,488, 1,402, 53,037, 2,813 |
| low | if_service | 57.86% | 90.16% | 21.01% | 34.08% | 2.47% | 50,609, 1,281, 44,117, 11,733 |
| balanced | if_base_retuned | 72.82% | 71.89% | 78.09% | 74.86% | 32.86% | 34,841, 17,049, 12,239, 43,611 |
| balanced | if_optimized | 71.40% | 66.84% | 88.96% | 76.33% | 47.49% | 27,245, 24,645, 6,167, 49,683 |
| balanced | if_complement | 66.86% | 61.83% | 94.28% | 74.68% | 62.66% | 19,377, 32,513, 3,192, 52,658 |
| balanced | if_protocol | 69.71% | 65.36% | 88.46% | 75.17% | 50.47% | 25,702, 26,188, 6,445, 49,405 |
| balanced | if_service | 71.40% | 66.84% | 88.96% | 76.33% | 47.49% | 27,245, 24,645, 6,167, 49,683 |
| maximum | if_base_retuned | 73.46% | 79.62% | 65.58% | 71.92% | 18.06% | 42,518, 9,372, 19,225, 36,625 |
| maximum | if_optimized | 71.08% | 78.43% | 60.98% | 68.61% | 18.05% | 42,526, 9,364, 21,794, 34,056 |
| maximum | if_complement | 69.32% | 77.45% | 57.57% | 66.04% | 18.04% | 42,528, 9,362, 23,698, 32,152 |
| maximum | if_protocol | 67.39% | 76.13% | 54.05% | 63.22% | 18.24% | 42,424, 9,466, 25,664, 30,186 |
| maximum | if_service | 71.08% | 78.43% | 60.98% | 68.61% | 18.05% | 42,526, 9,364, 21,794, 34,056 |

| Recorded attack family | Support | if_base_retuned | if_optimized | if_complement | if_protocol | if_service |
| --- | --- | --- | --- | --- | --- | --- |
| Analysis | 1594 | 17.38% | 8.66% | 12.55% | 7.59% | 8.66% |
| Backdoor | 1535 | 19.80% | 14.59% | 17.26% | 14.33% | 14.59% |
| DoS | 3806 | 10.06% | 21.86% | 14.90% | 9.41% | 21.86% |
| Exploits | 19844 | 3.16% | 30.18% | 15.46% | 4.80% | 30.18% |
| Fuzzers | 16150 | 4.93% | 4.53% | 4.81% | 3.85% | 4.53% |
| Generic | 4181 | 72.76% | 84.33% | 49.92% | 7.10% | 84.33% |
| Reconnaissance | 7522 | 3.88% | 3.59% | 3.59% | 3.08% | 3.59% |
| Shellcode | 1091 | 0.00% | 0.00% | 0.09% | 0.64% | 0.00% |
| Worms | 127 | 8.66% | 18.11% | 10.24% | 3.15% | 18.11% |

Standalone IF recall is insufficient evidence of added hybrid value: it may duplicate RF detections. The table below compares every hybrid against the same optimized RF decisions. Joint threshold changes can rescue some attacks and lose others; both directions are counted. The separate investigation policy uses the 99.5th normal tuning percentile and excludes RF alerts. Queue catches never erase immediate missed attacks.

| Candidate | Channel | Additional attacks | Lost attacks | Additional normal | Suppressed normal |
| --- | --- | --- | --- | --- | --- |
| if_base_retuned | investigation_0.5pct_normal_calibration | 25 | 0 | 295 | 0 |
| if_complement | investigation_0.5pct_normal_calibration | 44 | 0 | 259 | 0 |
| if_optimized | investigation_0.5pct_normal_calibration | 52 | 0 | 249 | 0 |
| if_protocol | investigation_0.5pct_normal_calibration | 19 | 0 | 265 | 0 |
| if_service | investigation_0.5pct_normal_calibration | 52 | 0 | 249 | 0 |
| rf_if_base_cond | immediate | 21 | 0 | 5 | 0 |
| rf_if_opt_cond | immediate | 52 | 47 | 23 | 13 |
| rf_if_opt_or | immediate | 0 | 0 | 0 | 0 |

Complementary IF parameters were selected against baseline RF inside fitting-only CV, then evaluated with optimized RF outside that search. Any mismatch is a measured limitation, not a reason to retune against outer or historical results. Protocol/service contexts are empirical benchmark strata, not evidence of live-network or novel-family detection.

## Selected parameters, variability and inference cost

| Outer fold | RF | XGBoost | Standalone IF | Complementary IF | Inner feasible RF/XGB/IF/complement |
| --- | --- | --- | --- | --- | --- |
| 0 | rf_v1 | xgb_depth6 | if_service | if_numeric | {'rf': True, 'xgb': True, 'if': True, 'if_complement': True} |
| 1 | rf_v1 | xgb_depth6 | if_service | if_service | {'rf': True, 'xgb': True, 'if': True, 'if_complement': True} |
| 2 | rf_v1 | xgb_depth6 | if_service | if_service | {'rf': True, 'xgb': True, 'if': True, 'if_complement': True} |
| 3 | rf_leaf2 | xgb_depth6 | if_service | if_numeric | {'rf': True, 'xgb': True, 'if': True, 'if_complement': True} |
| 4 | rf_leaf2 | xgb_depth6 | if_service | if_no_ttl | {'rf': True, 'xgb': True, 'if': True, 'if_complement': True} |

All parameter dictionaries and per-inner-fold confusion matrices, including unsuccessful candidates, are retained in registration.json and fold_*/search.json under the ignored cache. The fold JSON files embed those searches in the report directory too.

| Candidate | Role | Mean recall | Mean FPR | Mean F1 |
| --- | --- | --- | --- | --- |
| rf_base | evaluation | 83.90% | 2.33% | 90.18% |
| rf_base | fit | 90.34% | 0.01% | 94.92% |
| rf_base | tune | 84.14% | 2.49% | 90.26% |
| rf_optimized | evaluation | 84.32% | 2.35% | 90.42% |
| rf_optimized | fit | 90.35% | 0.02% | 94.92% |
| rf_optimized | tune | 84.50% | 2.49% | 90.47% |
| xgb_optimized | evaluation | 83.76% | 2.42% | 90.06% |
| xgb_optimized | fit | 84.70% | 1.62% | 90.97% |
| xgb_optimized | tune | 83.88% | 2.50% | 90.11% |

Generalization-gap rows use the same tuning-frozen Low threshold on each fitting, tuning and evaluation role. Fitting scores are in-sample and optimistic; tuning scores selected thresholds; evaluation scores are held out. Rates are descriptive fold means with repeated fitting populations, not additional independent observations.

| Inner-search candidate | Mean inner recall | Mean inner FPR |
| --- | --- | --- |
| rf_v1 | 82.87% | 2.41% |
| rf_deep | 82.77% | 2.41% |
| rf_leaf2 | 82.90% | 2.42% |
| rf_regularized | 81.37% | 2.52% |
| rf_balanced | 82.71% | 2.39% |
| rf_fuzzer_weight | 82.53% | 2.43% |
| xgb_depth4 | 82.03% | 2.49% |
| xgb_depth6 | 83.08% | 2.46% |
| xgb_regularized | 81.11% | 2.48% |
| if_v1 | 9.31% | 2.49% |
| if_small | 8.21% | 2.49% |
| if_large | 13.03% | 2.52% |
| if_subspace | 18.73% | 2.49% |
| if_no_ttl | 12.18% | 2.51% |
| if_behavior | 10.74% | 2.46% |
| if_numeric | 4.21% | 2.47% |
| if_protocol | 3.67% | 2.50% |
| if_service | 20.57% | 2.46% |

These inner-search means average outer-specific fitting-only validation rates; the fitting populations repeat across outer roles, so they are parameter-selection evidence rather than independent performance estimates. inner_search_metrics.csv includes full inner confusion metrics. inner_search_per_family.csv also shows family weighting effects within those searches.

| Candidate | Low fold recall mean ± SD | Low fold FPR mean ± SD |
| --- | --- | --- |
| rf_base | 83.90% ± 0.47 pp | 2.33% ± 0.32 pp |
| v1_hybrid | 83.12% ± 0.77 pp | 2.71% ± 0.50 pp |
| v2_conditional | 83.95% ± 0.41 pp | 2.34% ± 0.31 pp |
| rf_optimized | 84.32% ± 0.94 pp | 2.35% ± 0.34 pp |
| xgb_optimized | 83.76% ± 0.65 pp | 2.42% ± 0.37 pp |
| rf_if_base_cond | 84.36% ± 0.88 pp | 2.36% ± 0.34 pp |
| rf_if_opt_cond | 84.33% ± 0.93 pp | 2.37% ± 0.36 pp |
| rf_if_opt_or | 84.32% ± 0.94 pp | 2.35% ± 0.34 pp |

| Low paired delta vs baseline RF | Metric | Conditional 95% interval (pp) |
| --- | --- | --- |
| rf_optimized | recall | [+0.337, +0.501] |
| rf_optimized | fpr | [-0.027, +0.066] |
| rf_optimized | f1 | [+0.189, +0.285] |
| xgb_optimized | recall | [-0.326, +0.027] |
| xgb_optimized | fpr | [-0.002, +0.172] |
| xgb_optimized | f1 | [-0.238, -0.011] |
| rf_if_opt_cond | recall | [+0.338, +0.527] |
| rf_if_opt_cond | fpr | [-0.013, +0.089] |
| rf_if_opt_cond | f1 | [+0.187, +0.289] |

Bootstrap intervals resample original input groups from fixed OOF predictions (200 replicates). They exclude parameter/candidate-selection uncertainty, retraining uncertainty, temporal dependence and benchmark reuse; they are not independent confirmatory confidence intervals.

| Candidate | Mean ms | Median ms | p95 ms |
| --- | --- | --- | --- |
| rf_base | 21.25 | 18.28 | 33.82 |
| rf_optimized | 19.86 | 18.53 | 28.33 |
| xgb_optimized | 9.27 | 9.34 | 12.36 |
| rf_drop_ttl | 24.32 | 25.27 | 32.43 |
| rf_ttl_only | 25.42 | 26.01 | 27.90 |
| if_optimized | 70.96 | 70.74 | 78.39 |
| if_complement | 28.15 | 30.43 | 34.46 |
| if_protocol | 58.14 | 60.64 | 77.05 |
| if_service | 64.53 | 64.77 | 80.03 |
| rf_if_opt_cond | 46.21 | 37.95 | 68.04 |

Actual warmed one-row calls on identical fold0 development rows. Includes preprocessing; context IF currently computes global and active local scores. Hybrid includes both models and decision. Excludes SHAP, storage, capture and UI. Sequential single-run timings are descriptive, not a throughput or significance claim.

| Separate matched ablation timing pass | Mean ms | Median ms | p95 ms |
| --- | --- | --- | --- |
| rf_base | 29.05 | 30.36 | 38.61 |
| rf_drop_timing | 29.10 | 30.51 | 36.89 |

Separate paired timing pass for the timing-feature ablation and baseline RF on the same40 development rows as the main benchmark. Preserves the original timing file. Warmed model/preprocessing calls only; timings are descriptive.

## Readiness and remaining limitations

Keep all candidates experimental. This run intentionally has no historical evaluation gate, so a development gain cannot establish an improvement over the previously reported 54.40% historical Fuzzer result. Broad searches, family weighting, feature removal and local IFs may fail or trade recall for false alerts; use the measured tables and matched-rate comparisons. Retain unsuccessful results and do not choose new parameters after inspecting outer scores.

The five-fold protocol uses raw cleaned input groups, not capture time, host or session groups. Duplicates, conflicting labels, known encoded collisions, rare-category pooling and population bias remain. TTL reliance can reflect benchmark capture design; high benchmark recall does not establish reliability at a new site. Need independent time/site validation, label quality review, realistic low-prevalence precision, alert/queue budgets and compatible feature extraction before integration. No deployed model was selected or replaced in this run.

## Files, checks and reproduction

Protected pre-existing files checked: **276**, changed: **0**. V1/V2 research, models, website and Windows launch compatibility are preserved. Large models/caches remain Git-ignored. No push or merge occurred.

New implementation: research/optimize.py, opt_training.py, opt_policy.py, opt_diagnostics.py, opt_reporting.py, research/OPTIMIZATION.md and tests/test_optimization.py. Results are isolated under reports/targeted-opt-2026-12-07; large artifacts under data/processed/targeted-opt-2026-12-07. artifact_manifest.json supplies SHA-256 evidence checksums. [Reproduction instructions](../../research/OPTIMIZATION.md).

Research/backend JUnit: 83 tests, 0 failures, 0 errors, 0 skipped. Existing frontend results: frontend_tests.txt.

Independent saved-prediction, nested-membership and preservation checks: {'metric_records_recomputed': 3015, 'outer_rows': 107740, 'outer_coverage_min': 1, 'outer_coverage_max': 1, 'group_disjoint_nested_splits': 15, 'selected_parameters_verified': True, 'calibration_fpr_budgets_verified': True, 'protected_files_unchanged': 276, 'historical_evaluations_this_run': 0, 'regression_tests': 83}

## Primary implementation references

[RF parameters](https://scikit-learn.org/1.6/modules/generated/sklearn.ensemble.RandomForestClassifier.html), [IF scores and parameters](https://scikit-learn.org/1.6/modules/generated/sklearn.ensemble.IsolationForest.html), [XGBoost parameters](https://xgboost.readthedocs.io/en/stable/parameter.html). Installed versions are recorded in environment.json; documentation does not supply this project's evaluation results.
