# SentinelAI experimental V2 comparison — 7 December 2026

Selected experimental family: **Conditional OR**. Strongest Low-mode development detector including RF: **Conditional OR**.

Selection met the fixed pooled development FPR ceiling: **True**. No deployed model or website was changed. The selected candidate and all thresholds were frozen before V2 historical testing.

## Recommendation

Keep V2 experimental. Integration requires evidence of an incremental benefit over the retuned RF comparator, an acceptable false-alert/miss tradeoff across families, an operational queue budget and independent network validation. The measured research checks below inform that decision; they are not deployment safety guarantees.

Selected Low vs retuned RF: development **+5 false alerts**, **-24 immediate misses**; historical strict **+9 false alerts**, **-5 immediate misses**.

Conditional fusion wins the preregistered Low-mode development ranking, but its advantage over retuned RF is small and spends additional false alerts. At matched 3% FPR, interpolated recall is slightly below retuned RF. Retuned RF is the strongest practical detection comparator; separate anomaly investigation is a useful experimental workflow option with identical immediate predictions. Joint OR disables its immediate IF branch in all five Low-mode folds and reproduces retuned RF. Learned fusion does not improve Low-mode recall or FPR over retuned RF. These are unsuccessful fusion gains, not hidden positive results.

The selected candidate's historical strict Low FPR is **9.25%**, exceeding the fixed 3% ceiling despite development FPR **2.34%**. Relative to original V1 on that historical set, it changes false alerts by **-81** and misses by **-237**. Its strict Low F1 (91.6681%) is slightly below retuned RF (91.6718%). The false-alert target therefore does not transfer to the historical distribution. V2 is **not ready for deployment integration**; retain the experimental branch and use RF thresholding plus a separate anomaly queue as the next research direction, subject to new validation.

| Population | FPR ≤3% | Recall drop ≤0.5 pp | Family drop ≤2 pp (n≥100) | Worst supported family vs RF | Δ FP vs RF | Δ misses vs RF |
| --- | --- | --- | --- | --- | --- | --- |
| Grouped development | True | True | True | Backdoor +0.00 pp | +5 | -24 |
| Historical strict | False | True | True | Analysis +0.00 pp | +9 | -5 |

## Protocol and leakage controls

The original 107,740 deduplicated training rows and exact five grouped outer folds are reused. Each fold reserves disjoint fitting, tuning and evaluation feature groups. RF200/depth20 and normal-only IF120/max_samples512 remain unchanged. Both base preprocessors fit only on their fitting roles. No historical labels are loaded during V2 development.

The lightweight fusion is StandardScaler + LogisticRegression(C=1), using clipped RF log-odds, IF novelty and their interaction. Within each outer fitting role, three GroupKFold base fits generate one unseen-group prediction per meta row. The meta scaler and labels use only that role. Global outer OOF scores are not reused for meta training. Tuning rows never fit base models or the fusion model. Outer evaluation rows never choose that fold's thresholds.

Low uses a preregistered 2.5% inner FPR ceiling (0.5 pp margin against the fixed 3% outer ceiling), equally for retuned RF and all new families. Balanced maximizes inner F1; Maximum maximizes recall under an 18% inner FPR ceiling. Joint OR searches all RF cutoffs and seven normal IF quantiles plus IF-off; conditional OR additionally searches registered RF floors 0/.10/.25/.40/.60. New architectures are selected on pooled grouped development Low recall under 3% FPR, with registered ties. This is model selection evidence, not a fresh confirmatory estimate of the winner.

Separate investigation intentionally has exactly the same immediate predictions as retuned RF. RF/IF anomalies below the immediate cutoff enter a disjoint investigation queue; near-cutoff rows may enter review. Queue hits do not remove immediate missed attacks. Original RF/V1 modes remain unchanged and reproduce the baseline counts.

Protocol fingerprint: `faf0e71d012f579436114108abe17a96387a4e6112cc0e899904329fb96bc8d3`. Recipe: `3e42991a25b06304e5078df709dd8bd9c4bfc13e683588819b455c857ae85101`. Baseline split semantic hash: `7a43641f3dc672968b1f923b40b5fe9d9d2ec1e16a315cd820472cf59b274e33`.

## Grouped development: all candidates

Headline confusion matrices are ordered [[TN, FP], [FN, TP]]. FP means a normal flow receiving an immediate alert; FN means an attack without an immediate alert.

| Mode | Candidate | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| maximum | RF original | 92.74% | 89.08% | 98.02% | 93.33% | 12.94% | 45,178, 6,712, 1,107, 54,743 |
| maximum | V1 hybrid | 90.75% | 85.98% | 98.16% | 91.67% | 17.23% | 42,950, 8,940, 1,027, 54,823 |
| maximum | RF retuned | 91.29% | 85.82% | 99.67% | 92.23% | 17.73% | 42,689, 9,201, 183, 55,667 |
| maximum | Joint OR | 91.29% | 85.82% | 99.67% | 92.23% | 17.73% | 42,689, 9,201, 183, 55,667 |
| maximum | Conditional OR | 91.29% | 85.82% | 99.66% | 92.22% | 17.72% | 42,693, 9,197, 189, 55,661 |
| maximum | Separate investigation | 91.29% | 85.82% | 99.67% | 92.23% | 17.73% | 42,689, 9,201, 183, 55,667 |
| maximum | Learned fusion | 91.31% | 85.85% | 99.67% | 92.24% | 17.69% | 42,713, 9,177, 186, 55,664 |
| balanced | RF original | 93.28% | 91.67% | 95.74% | 93.66% | 9.36% | 47,032, 4,858, 2,379, 53,471 |
| balanced | V1 hybrid | 92.35% | 90.07% | 95.80% | 92.84% | 11.37% | 45,990, 5,900, 2,347, 53,503 |
| balanced | RF retuned | 93.26% | 91.70% | 95.65% | 93.64% | 9.31% | 47,057, 4,833, 2,429, 53,421 |
| balanced | Joint OR | 93.26% | 91.70% | 95.65% | 93.64% | 9.31% | 47,057, 4,833, 2,429, 53,421 |
| balanced | Conditional OR | 93.27% | 91.67% | 95.71% | 93.65% | 9.36% | 47,035, 4,855, 2,398, 53,452 |
| balanced | Separate investigation | 93.26% | 91.70% | 95.65% | 93.64% | 9.31% | 47,057, 4,833, 2,429, 53,421 |
| balanced | Learned fusion | 93.28% | 91.72% | 95.67% | 93.65% | 9.30% | 47,066, 4,824, 2,420, 53,430 |
| low | RF original | 90.20% | 97.66% | 83.08% | 89.78% | 2.14% | 50,780, 1,110, 9,452, 46,398 |
| low | V1 hybrid | 89.95% | 97.06% | 83.12% | 89.55% | 2.71% | 50,485, 1,405, 9,427, 46,423 |
| low | RF retuned | 90.53% | 97.48% | 83.91% | 90.19% | 2.33% | 50,680, 1,210, 8,989, 46,861 |
| low | Joint OR | 90.53% | 97.48% | 83.91% | 90.19% | 2.33% | 50,680, 1,210, 8,989, 46,861 |
| low | Conditional OR | 90.55% | 97.47% | 83.95% | 90.21% | 2.34% | 50,675, 1,215, 8,965, 46,885 |
| low | Separate investigation | 90.53% | 97.48% | 83.91% | 90.19% | 2.33% | 50,680, 1,210, 8,989, 46,861 |
| low | Learned fusion | 90.49% | 97.48% | 83.82% | 90.14% | 2.34% | 50,678, 1,212, 9,035, 46,815 |

![Frozen policy frontiers](development_frontiers.png)

## Comparisons at matched rates

The following values interpolate nondominated outer operating points whose policies were frozen on inner tuning rows. They are expected randomized mixtures, not measured integer confusion matrices or deployable thresholds. They are diagnostic only, never used to select a test threshold. The original V1/RF frontier has three original modes plus literal alert-none/all endpoints; retuned RF has the full registered ladder and is the stronger comparator.

| Candidate | Recall at 1% FPR | Recall at 3% FPR | Recall at 5% FPR | FPR at 90% recall | FPR at 95% recall | FPR at 98% recall |
| --- | --- | --- | --- | --- | --- | --- |
| RF original | 38.84% | 84.59% | 88.09% | 6.09% | 8.94% | 12.91% |
| V1 hybrid | 30.70% | 83.55% | 86.48% | 7.41% | 10.83% | 16.83% |
| RF retuned | 77.01% | 85.95% | 90.57% | 4.63% | 8.49% | 12.92% |
| Joint OR | 77.01% | 85.95% | 90.57% | 4.63% | 8.49% | 12.92% |
| Conditional OR | 77.01% | 85.87% | 90.52% | 4.64% | 8.46% | 12.97% |
| Separate investigation | 77.01% | 85.95% | 90.57% | 4.63% | 8.49% | 12.92% |
| Learned fusion | 76.90% | 85.94% | 90.56% | 4.63% | 8.48% | 12.96% |

Calibration-matched policies below use each fold's inner RF/V1 reference FPR or recall, then measure actual outer rates. Exact outer equality is not promised, because the distributions differ. Every reference/mode combination is also in `development_metrics.csv`.

| Candidate | Inner reference operation | Actual outer FPR | Actual outer recall | FP | Misses |
| --- | --- | --- | --- | --- | --- |
| RF retuned | match_v1_low_fpr | 2.60% | 84.73% | 1347 | 8526 |
| RF retuned | match_v1_low_recall | 2.15% | 83.12% | 1116 | 9427 |
| RF retuned | match_rf_low_fpr | 2.14% | 83.09% | 1110 | 9447 |
| RF retuned | match_rf_low_recall | 2.14% | 83.09% | 1110 | 9447 |
| Joint OR | match_v1_low_fpr | 2.60% | 84.73% | 1347 | 8526 |
| Joint OR | match_v1_low_recall | 2.15% | 83.12% | 1116 | 9427 |
| Joint OR | match_rf_low_fpr | 2.14% | 83.09% | 1110 | 9447 |
| Joint OR | match_rf_low_recall | 2.14% | 83.09% | 1110 | 9447 |
| Conditional OR | match_v1_low_fpr | 2.60% | 84.74% | 1350 | 8521 |
| Conditional OR | match_v1_low_recall | 2.15% | 83.11% | 1116 | 9432 |
| Conditional OR | match_rf_low_fpr | 2.15% | 83.10% | 1114 | 9436 |
| Conditional OR | match_rf_low_recall | 2.14% | 83.07% | 1112 | 9458 |
| Separate investigation | match_v1_low_fpr | 2.60% | 84.73% | 1347 | 8526 |
| Separate investigation | match_v1_low_recall | 2.15% | 83.12% | 1116 | 9427 |
| Separate investigation | match_rf_low_fpr | 2.14% | 83.09% | 1110 | 9447 |
| Separate investigation | match_rf_low_recall | 2.14% | 83.09% | 1110 | 9447 |
| Learned fusion | match_v1_low_fpr | 2.58% | 84.62% | 1340 | 8589 |
| Learned fusion | match_v1_low_recall | 2.14% | 83.09% | 1110 | 9447 |
| Learned fusion | match_rf_low_fpr | 2.14% | 83.04% | 1111 | 9471 |
| Learned fusion | match_rf_low_recall | 2.13% | 83.06% | 1106 | 9462 |

## Variability and per-family detection

Each family below is a ground-truth slice of binary attack detection. The detector does not predict attack-family labels. All candidate/mode/family metrics and misses are in `development_per_family.csv`.

| Recorded family | Attacks | RF original | V1 hybrid | RF retuned | Conditional OR |
| --- | --- | --- | --- | --- | --- |
| Analysis | 1594 | 78.98% | 79.30% | 79.23% | 79.42% |
| Backdoor | 1535 | 98.83% | 98.83% | 99.02% | 99.02% |
| DoS | 3806 | 96.79% | 96.82% | 97.24% | 97.24% |
| Exploits | 19844 | 96.51% | 96.51% | 96.84% | 96.85% |
| Fuzzers | 16150 | 49.83% | 49.94% | 52.02% | 52.14% |
| Generic | 4181 | 99.26% | 99.26% | 99.33% | 99.33% |
| Reconnaissance | 7522 | 98.92% | 98.92% | 99.04% | 99.04% |
| Shellcode | 1091 | 93.77% | 93.77% | 94.32% | 94.32% |
| Worms | 127 | 98.43% | 98.43% | 100.00% | 100.00% |

| Candidate | Low recall mean ± fold SD | Low FPR mean ± fold SD |
| --- | --- | --- |
| RF original | 83.07% ± 0.81 pp | 2.14% ± 0.38 pp |
| V1 hybrid | 83.12% ± 0.77 pp | 2.71% ± 0.50 pp |
| RF retuned | 83.90% ± 0.47 pp | 2.33% ± 0.32 pp |
| Joint OR | 83.90% ± 0.47 pp | 2.33% ± 0.32 pp |
| Conditional OR | 83.95% ± 0.41 pp | 2.34% ± 0.31 pp |
| Separate investigation | 83.90% ± 0.47 pp | 2.33% ± 0.32 pp |
| Learned fusion | 83.82% ± 0.31 pp | 2.33% ± 0.29 pp |

| Selected minus retuned RF, Low | Conditional 95% group-bootstrap interval (pp) |
| --- | --- |
| recall | [+0.027, +0.061] |
| fpr | [+0.002, +0.017] |
| f1 | [+0.011, +0.034] |

Conditional, post-selection group bootstrap of fixed OOF predictions; does not account for candidate-selection or retraining uncertainty.

## Historical evaluation after freeze

Final models use the original-v1 **86,115 fitting / 21,625 tuning** training roles. The exact original frozen RF/IF base bundle is reused read-only; final logistic fusion uses three group-cross-fitted training-only base fits. Selected family: Conditional OR. Unselected new architectures were not scored on historical labels. RF original, V1 and retuned RF are the preregistered baselines.

Frozen at `2026-12-07T11:21:09.384797+00:00`; candidate fingerprint `37a17ae118ae89bba8f849982e60fa4430243797d247dc9dd37e0422f175841d`. See `historical_access.jsonl` for post-freeze access. All RF/V1 original historical confusion cells reproduce the saved baseline: **True**.

| Frozen Low candidate | RF/fusion cutoff | IF immediate cutoff | RF gate floor | Investigation cutoff |
| --- | --- | --- | --- | --- |
| RF original | 0.775000000 | 0.651815774 | 0.000000000 | 2.000000000 |
| V1 hybrid | 0.775000000 | 0.651815774 | 0.000000000 | 2.000000000 |
| RF retuned | 0.757063687 | 2.000000000 | 0.000000000 | 2.000000000 |
| Joint OR | 0.757063687 | 2.000000000 | 0.000000000 | 0.651815774 |
| Conditional OR | 0.757063687 | 0.618269233 | 0.600000000 | 0.651815774 |
| Separate investigation | 0.757063687 | 2.000000000 | 0.000000000 | 0.651815774 |
| Learned fusion | 0.780266476 | 2.000000000 | 0.000000000 | 0.651815774 |

Cutoff 2 disables an IF/queue branch. The learned-fusion cutoff applies to its uncalibrated fusion score, rather than the RF score. RF original ignores the IF cutoff. Full settings for all modes and registered comparison operations are frozen in `final_config.json`.

### Feature-disjoint historical set (73,790 rows)

| Mode | Candidate | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| maximum | RF original | 83.06% | 75.54% | 99.57% | 85.90% | 34.73% | 23,187, 12,340, 163, 38,100 |
| maximum | V1 hybrid | 79.90% | 72.18% | 99.65% | 83.72% | 41.37% | 20,829, 14,698, 133, 38,130 |
| maximum | RF retuned | 80.08% | 72.27% | 99.93% | 83.88% | 41.30% | 20,854, 14,673, 27, 38,236 |
| maximum | Conditional OR | 80.08% | 72.27% | 99.93% | 83.88% | 41.30% | 20,854, 14,673, 27, 38,236 |
| balanced | RF original | 86.44% | 80.04% | 98.39% | 88.27% | 26.42% | 26,140, 9,387, 616, 37,647 |
| balanced | V1 hybrid | 85.35% | 78.68% | 98.42% | 87.45% | 28.73% | 25,321, 10,206, 606, 37,657 |
| balanced | RF retuned | 86.41% | 79.99% | 98.41% | 88.25% | 26.52% | 26,107, 9,420, 608, 37,655 |
| balanced | Conditional OR | 86.41% | 79.98% | 98.41% | 88.25% | 26.52% | 26,104, 9,423, 608, 37,655 |
| low | RF original | 91.45% | 92.19% | 91.25% | 91.72% | 8.33% | 32,569, 2,958, 3,348, 34,915 |
| low | V1 hybrid | 90.91% | 91.21% | 91.26% | 91.24% | 9.47% | 32,161, 3,366, 3,343, 34,920 |
| low | RF retuned | 91.34% | 91.47% | 91.87% | 91.67% | 9.22% | 32,251, 3,276, 3,111, 35,152 |
| low | Conditional OR | 91.34% | 91.45% | 91.88% | 91.67% | 9.25% | 32,242, 3,285, 3,106, 35,157 |

| Recorded family | Attacks | RF original | V1 hybrid | RF retuned | Conditional OR |
| --- | --- | --- | --- | --- | --- |
| Analysis | 552 | 89.86% | 89.86% | 90.22% | 90.22% |
| Backdoor | 579 | 99.31% | 99.31% | 99.48% | 99.48% |
| DoS | 2085 | 96.74% | 96.74% | 97.07% | 97.07% |
| Exploits | 9330 | 96.73% | 96.73% | 97.11% | 97.11% |
| Fuzzers | 5801 | 51.40% | 51.49% | 54.32% | 54.40% |
| Generic | 17149 | 99.87% | 99.87% | 99.90% | 99.90% |
| Reconnaissance | 2358 | 97.92% | 97.92% | 98.43% | 98.43% |
| Shellcode | 365 | 93.70% | 93.70% | 95.07% | 95.07% |
| Worms | 44 | 97.73% | 97.73% | 97.73% | 97.73% |

Fuzzers remain the major gap: the selected Low policy detects only 54.40% of 5,801 strict historical Fuzzer attacks, missing 2,645. This dominates the remaining misses despite high recall for Generic attacks. Worms have only 44 strict examples, so their high measured recall is uncertain. Aggregate recall must not be presented as uniform family coverage.

### Official historical set (82,332 rows)

| Mode | Candidate | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| maximum | RF original | 84.14% | 77.81% | 99.61% | 87.37% | 34.81% | 24,121, 12,879, 175, 45,157 |
| maximum | V1 hybrid | 80.26% | 73.72% | 99.70% | 84.76% | 43.55% | 20,886, 16,114, 136, 45,196 |
| maximum | RF retuned | 81.44% | 74.82% | 99.93% | 85.57% | 41.21% | 21,753, 15,247, 30, 45,302 |
| maximum | Conditional OR | 81.44% | 74.82% | 99.93% | 85.57% | 41.21% | 21,753, 15,247, 30, 45,302 |
| balanced | RF original | 87.22% | 81.88% | 98.61% | 89.47% | 26.74% | 27,106, 9,894, 630, 44,702 |
| balanced | V1 hybrid | 85.30% | 79.57% | 98.63% | 88.08% | 31.03% | 25,519, 11,481, 620, 44,712 |
| balanced | RF retuned | 87.18% | 81.83% | 98.63% | 89.45% | 26.84% | 27,070, 9,930, 622, 44,710 |
| balanced | Conditional OR | 87.18% | 81.82% | 98.63% | 89.44% | 26.85% | 27,067, 9,933, 622, 44,710 |
| low | RF original | 92.15% | 93.15% | 92.55% | 92.85% | 8.34% | 33,915, 3,085, 3,376, 41,956 |
| low | V1 hybrid | 91.66% | 92.32% | 92.56% | 92.44% | 9.44% | 33,507, 3,493, 3,371, 41,961 |
| low | RF retuned | 92.01% | 92.46% | 93.08% | 92.77% | 9.29% | 33,561, 3,439, 3,137, 42,195 |
| low | Conditional OR | 92.01% | 92.44% | 93.09% | 92.77% | 9.32% | 33,550, 3,450, 3,132, 42,200 |

The strict set removes feature peers anywhere in official training. Both sets were examined in earlier work and are historically exposed. No post-test model/threshold changes were made. A new time/site dataset is required for an independent confirmatory claim.

![Actual false alerts and misses](false_alerts_and_misses.png)

## Investigation workload and inference time

| Development Low candidate | Immediate FP | Immediate misses | Investigation attacks | Investigation normal | Review flows |
| --- | --- | --- | --- | --- | --- |
| RF original | 1110 | 9452 | 0 | 0 | 3268 |
| V1 hybrid | 1405 | 9427 | 0 | 0 | 3262 |
| RF retuned | 1210 | 8989 | 0 | 0 | 3181 |
| Joint OR | 1210 | 8989 | 25 | 295 | 3173 |
| Conditional OR | 1215 | 8965 | 15 | 291 | 3163 |
| Separate investigation | 1210 | 8989 | 25 | 295 | 3173 |
| Learned fusion | 1212 | 9035 | 21 | 295 | 2882 |

| Historical strict Low candidate | Immediate FP | Immediate misses | Investigation attacks | Investigation normal | Review flows |
| --- | --- | --- | --- | --- | --- |
| RF original | 2958 | 3348 | 0 | 0 | 2603 |
| V1 hybrid | 3366 | 3343 | 0 | 0 | 2603 |
| RF retuned | 3276 | 3111 | 0 | 0 | 2637 |
| Conditional OR | 3285 | 3106 | 3 | 406 | 2633 |

| Candidate | Mean ms | Median ms | p95 ms |
| --- | --- | --- | --- |
| RF original | 67.12 | 67.71 | 79.80 |
| V1 hybrid | 95.50 | 90.02 | 127.57 |
| RF retuned | 64.00 | 63.08 | 84.35 |
| Joint OR | 93.05 | 87.84 | 127.55 |
| Conditional OR | 95.40 | 90.33 | 131.71 |
| Separate investigation | 85.36 | 79.39 | 112.66 |
| Learned fusion | 95.31 | 91.31 | 124.76 |

Actual warmed one-row experimental-engine calls on identical development-only rows, Low policies. RF-only skips IF; all investigation-capable policies compute IF. Learned fusion includes scaler/logistic overhead. Excludes SHAP, storage, network, capture and UI. Timings are not live throughput.

## Limitations and unsuccessful paths

A selected fusion must beat the retuned RF baseline to justify detection complexity. A lower FP count accompanied by more misses is a tradeoff, not an unconditional improvement. Separate investigation changes response workflow, not immediate accuracy. OR rules can spend their FP budget on IF anomalies that add little attack recall. Learned fusion can inherit training/calibration distribution shift; its score is not a calibrated probability and can worsen rare-family detection. Evaluate these statements against the tables rather than assuming a successful experiment.

The established audit found duplicate/conflicting input groups, historical train/test overlap and encoded collisions after rare-category preprocessing. Raw feature grouping is preserved rather than changing the benchmark mid-experiment. No time/site/session identifiers are available for stronger grouping. Meta cross-fit bases see two thirds of each fitting role; their score distribution can differ from the final base fit. Known-family binary evaluation does not establish novel-attack detection, family classification, real-time capture feasibility or operational precision under realistic low attack prevalence. Broad hyperparameter searches, new features, probability calibration and live capture remain outside this phase.

## Verification and artifacts

Protected pre-existing files checked: **184**, changed: **0**. Includes original models, datasets, baseline research and existing application files. Large V2 models and prediction caches remain Git-ignored. No deployment, website edit, push or merge was performed. Independent verification recomputed 875 saved metric records, checked one-time outer coverage and all 18 meta cross-fit memberships; see `verification.json`. The verification utility is saved outside the project at `../../work/verify_v2_evidence.py` (relative to the repository root).

New implementation: `research/v2.py`, `research/v2_policy.py`, `research/v2_training.py`, `research/v2_reporting.py`, `research/V2.md`, `tests/test_v2_policy.py`. All other newly generated files are evidence under this report directory or ignored research caches. `artifact_manifest.json` records SHA-256 checksums for this run's reports, source, tests and cached experimental models/scores. `selected_freeze.json` is the pre-historical-evaluation snapshot.

Reproduce with the sequential commands in [research/V2.md](../../research/V2.md). Original requirements-lock.txt supplies all dependencies; no new dependency or application configuration is needed.

Backend/research regression JUnit: 74 tests, 0 failures, 0 errors, 0 skipped. Frontend regression results are stored separately in `frontend_tests.txt`.

## References

[scikit-learn stacking documentation](https://scikit-learn.org/1.6/modules/ensemble.html#stacking): train a combining estimator with out-of-fold predictions. [Threshold tuning documentation](https://scikit-learn.org/1.6/modules/classification_threshold.html): decision thresholds require validation separated from final evaluation.
