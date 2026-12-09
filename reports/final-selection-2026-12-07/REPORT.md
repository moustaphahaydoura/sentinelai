# SentinelAI final experimental model selection — 7 December 2026

Recommended frozen candidate: **Nested feature-selected RF**, final fitted feature/parameter choice **drop_timing__rf_leaf2**. Controlled offline experimental integration ready: **True**. Production/live-network readiness: **False**. Independent validation performed: **False**.

The website, deployed V1 models and every previous research artifact remain unchanged. This report evaluates the final selection procedure, exports an inference-only artifact compatible with the existing application environment, and freezes its exact inputs, parameters, modes and queues. It does not claim a newly untouched test or real-network validation.

## Decision and evidence

| Detector | Mean accuracy | Mean precision | Mean recall | Mean F1 | Mean FPR | FP range across seeds | Miss range across seeds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original RF recipe | 90.22% | 97.69% | 83.09% | 89.80% | 2.12% | 1,057–1,127 | 9,259–9,619 |
| Retuned RF | 90.55% | 97.49% | 83.93% | 90.20% | 2.33% | 1,206–1,210 | 8,950–8,989 |
| V1 hybrid recipe | 89.97% | 97.09% | 83.13% | 89.57% | 2.68% | 1,362–1,405 | 9,240–9,593 |
| V2 conditional | 90.56% | 97.46% | 83.98% | 90.22% | 2.35% | 1,215–1,235 | 8,913–8,965 |
| Nested no-timing RF | 91.32% | 97.51% | 85.44% | 91.08% | 2.35% | 1,208–1,229 | 8,068–8,191 |
| Nested feature-selected RF | 91.32% | 97.51% | 85.44% | 91.08% | 2.35% | 1,208–1,229 | 8,068–8,191 |

The selected procedure improves Low-mode recall in **15/15** outer fold/seed comparisons, with gains of **0.862 to 2.293 percentage points**. At a matched 3% FPR, mean interpolated recall is **87.36%**, versus **85.96%** for retuned RF. The fixed Low operating points primarily improve recall; they do not establish a reduction in false positives.

Fuzzer recall remains a major weakness: **56.34%**, versus **52.07%** for retuned RF. These are development binary-detection slices. Better known-family performance does not establish attack-family classification or zero-day detection.

Feature/parameter selections across 15 primary outer evaluations: `{'drop_timing__rf_v1': 12, 'drop_timing__rf_leaf2': 3}`. The final model uses **31** alert inputs. Selection of features and RF settings occurred only inside each fitting role; outer tuning labels set operating cutoffs; outer evaluation measured them. The primary architecture gates pass: **True**. The separate 31-input grouped sensitivity passes direction/FPR checks: **True**, supported-family checks: **True**.

Readiness is limited to a controlled offline experimental adapter/feature flag with benchmark-only labels and no automatic response. The current application is not wired to this artifact. Queues remain disabled by default. Independent compatible data, feature extraction and operational workload validation are required before a production or live-network claim.

RF score review is the stronger first investigation path on known development attacks. At the 0.5% normal-calibration budget, canonical RF review recovers 910 misses with 272 normal cases; service IF recovers 58 with 268 normal cases. Beyond RF review, service IF adds 48 attacks and 268 normal cases. Retain service IF as an optional, separately labelled anomaly research view; it is not evidence for immediate attack alerts or automatic response.

## Protocol, seeds and selection boundaries

Protocol fingerprint `faf0e71d012f579436114108abe17a96387a4e6112cc0e899904329fb96bc8d3`; primary split digest `7a43641f3dc672968b1f923b40b5fe9d9d2ec1e16a315cd820472cf59b274e33`; registered recipe `68007b992a0f99fa9d0f6b2138bc39bf05c744f0c3d096ab66a253d36aa88f20`. All 107,740 development rows retain their original order and five fixed outer grouped roles. Seeds 42/1729/2026 vary RF/IF estimators while keeping partitions fixed, isolating estimator randomness. They are not 3N independent records or independent new split populations.

Within each outer fitting role, three disjoint group splits have fitting/calibration/validation roles. Four registered candidates cross all 40 versus 31 non-timing-group inputs with RF_v1 versus RF_leaf2 settings. Inner calibration sets a 2.5% FPR cutoff; inner validation ranks recall under 3% FPR, then lower FPR, fewer features and registered order. A separate no-timing-only procedure selects between the two 31-input settings. Both preprocessors and estimators see only fitting rows. Original seed 42 fitting caches are reused read-only only when membership and configuration match, with SHA256 origins recorded.

After selection, refit on outer fitting rows. Outer tuning sets Low 2.5% calibration FPR, Balanced maxF1 and Maximum 18% calibration FPR, plus fixed rate ladders. Outer evaluation never chooses that fold's parameters/features/cutoffs. Original RF/V1 are unchanged recipes refitted on each fitting role, not global deployed weights (which would have seen some evaluation groups). Seed 42 baseline counts exactly reproduce the preserved grouped results. All other seeds repeat the same recipes.

The architecture gate requires Low FPR≤3% for every estimator seed, no mean recall regression against retuned RF, and no mean family recall drop>2 percentage points for support≥100. Eligible procedures rank by mean recall, then FPR and registered simplicity. The 31-group sensitivity informs readiness and is not used to retune the registered procedures. This is staged development model selection, not an unbiased new confirmation of the winning architecture.

## Primary comparison: canonical estimator seed 42

Confusions are [[TN,FP],[FN,TP]]. All headline misses and false positives concern immediate alerts, regardless of later investigation.

| Mode | Detector | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| low | Original RF recipe | 90.20% | 97.66% | 83.08% | 89.78% | 2.14% | 50,780, 1,110, 9,452, 46,398 |
| low | Retuned RF | 90.53% | 97.48% | 83.91% | 90.19% | 2.33% | 50,680, 1,210, 8,989, 46,861 |
| low | V1 hybrid recipe | 89.95% | 97.06% | 83.12% | 89.55% | 2.71% | 50,485, 1,405, 9,427, 46,423 |
| low | V2 conditional | 90.55% | 97.47% | 83.95% | 90.21% | 2.34% | 50,675, 1,215, 8,965, 46,885 |
| low | Nested no-timing RF | 91.26% | 97.50% | 85.33% | 91.01% | 2.36% | 50,666, 1,224, 8,191, 47,659 |
| low | Nested feature-selected RF | 91.26% | 97.50% | 85.33% | 91.01% | 2.36% | 50,666, 1,224, 8,191, 47,659 |
| balanced | Original RF recipe | 93.28% | 91.67% | 95.74% | 93.66% | 9.36% | 47,032, 4,858, 2,379, 53,471 |
| balanced | Retuned RF | 93.26% | 91.70% | 95.65% | 93.64% | 9.31% | 47,057, 4,833, 2,429, 53,421 |
| balanced | V1 hybrid recipe | 92.35% | 90.07% | 95.80% | 92.84% | 11.37% | 45,990, 5,900, 2,347, 53,503 |
| balanced | V2 conditional | 93.27% | 91.67% | 95.71% | 93.65% | 9.36% | 47,035, 4,855, 2,398, 53,452 |
| balanced | Nested no-timing RF | 93.69% | 92.54% | 95.52% | 94.01% | 8.28% | 47,591, 4,299, 2,503, 53,347 |
| balanced | Nested feature-selected RF | 93.69% | 92.54% | 95.52% | 94.01% | 8.28% | 47,591, 4,299, 2,503, 53,347 |
| maximum | Original RF recipe | 92.74% | 89.08% | 98.02% | 93.33% | 12.94% | 45,178, 6,712, 1,107, 54,743 |
| maximum | Retuned RF | 91.29% | 85.82% | 99.67% | 92.23% | 17.73% | 42,689, 9,201, 183, 55,667 |
| maximum | V1 hybrid recipe | 90.75% | 85.98% | 98.16% | 91.67% | 17.23% | 42,950, 8,940, 1,027, 54,823 |
| maximum | V2 conditional | 91.29% | 85.82% | 99.66% | 92.22% | 17.72% | 42,693, 9,197, 189, 55,661 |
| maximum | Nested no-timing RF | 91.34% | 85.84% | 99.75% | 92.27% | 17.71% | 42,699, 9,191, 139, 55,711 |
| maximum | Nested feature-selected RF | 91.34% | 85.84% | 99.75% | 92.27% | 17.71% | 42,699, 9,191, 139, 55,711 |

## Matched false-positive rates and recall

The table interpolates nondominated outer points from tuning-frozen policy ladders. Values represent expected randomized mixtures, not measured integer confusions or deployable exact-rate cutoffs. Original RF/V1 have sparse three-mode ladders; fully retuned RF is the stronger comparator. No evaluation labels select a new threshold.

| Detector | Recall @1% FPR | Recall @3% FPR | Recall @5% FPR | FPR @90% recall | FPR @95% recall |
| --- | --- | --- | --- | --- | --- |
| Original RF recipe | 38.84% | 84.59% | 88.09% | 6.09% | 8.94% |
| Retuned RF | 77.01% | 85.95% | 90.57% | 4.63% | 8.49% |
| V1 hybrid recipe | 30.70% | 83.55% | 86.48% | 7.41% | 10.83% |
| V2 conditional | 77.01% | 85.87% | 90.52% | 4.64% | 8.46% |
| Nested no-timing RF | 78.41% | 87.26% | 91.57% | 4.10% | 7.60% |
| Nested feature-selected RF | 78.41% | 87.26% | 91.57% | 4.10% | 7.60% |

![Nested model comparison](nested_comparison.png)

## Fold/seed consistency and uncertainty

| Seed | Fold | Joint feature/parameter choice | No-timing-only choice | Selected Low recall | Selected Low FPR | Selected minus retuned recall (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| 42 | 0 | drop_timing__rf_v1 | drop_timing__rf_v1 | 85.30% | 2.32% | +1.309 |
| 42 | 1 | drop_timing__rf_v1 | drop_timing__rf_v1 | 85.32% | 2.11% | +1.324 |
| 42 | 2 | drop_timing__rf_v1 | drop_timing__rf_v1 | 84.16% | 2.13% | +1.045 |
| 42 | 3 | drop_timing__rf_v1 | drop_timing__rf_v1 | 85.96% | 2.90% | +1.946 |
| 42 | 4 | drop_timing__rf_v1 | drop_timing__rf_v1 | 85.91% | 2.32% | +1.527 |
| 1729 | 0 | drop_timing__rf_v1 | drop_timing__rf_v1 | 85.35% | 2.39% | +1.757 |
| 1729 | 1 | drop_timing__rf_v1 | drop_timing__rf_v1 | 85.47% | 2.14% | +1.102 |
| 1729 | 2 | drop_timing__rf_v1 | drop_timing__rf_v1 | 84.64% | 2.30% | +1.436 |
| 1729 | 3 | drop_timing__rf_leaf2 | drop_timing__rf_leaf2 | 85.81% | 2.79% | +1.983 |
| 1729 | 4 | drop_timing__rf_leaf2 | drop_timing__rf_leaf2 | 85.89% | 2.22% | +1.314 |
| 2026 | 0 | drop_timing__rf_v1 | drop_timing__rf_v1 | 85.65% | 2.29% | +1.458 |
| 2026 | 1 | drop_timing__rf_v1 | drop_timing__rf_v1 | 85.48% | 2.02% | +0.862 |
| 2026 | 2 | drop_timing__rf_v1 | drop_timing__rf_v1 | 84.68% | 2.26% | +1.700 |
| 2026 | 3 | drop_timing__rf_leaf2 | drop_timing__rf_leaf2 | 85.78% | 2.76% | +2.293 |
| 2026 | 4 | drop_timing__rf_v1 | drop_timing__rf_v1 | 86.16% | 2.29% | +1.607 |

| Detector | Seed | Low recall | Low FPR | Matched 3%-FPR recall |
| --- | --- | --- | --- | --- |
| Original RF recipe | 42 | 83.08% | 2.14% | 84.59% |
| Original RF recipe | 1729 | 82.78% | 2.04% | 84.43% |
| Original RF recipe | 2026 | 83.42% | 2.17% | 84.84% |
| Retuned RF | 42 | 83.91% | 2.33% | 85.95% |
| Retuned RF | 1729 | 83.92% | 2.33% | 85.99% |
| Retuned RF | 2026 | 83.97% | 2.32% | 85.95% |
| V1 hybrid recipe | 42 | 83.12% | 2.71% | 83.55% |
| V1 hybrid recipe | 1729 | 82.82% | 2.62% | 83.37% |
| V1 hybrid recipe | 2026 | 83.46% | 2.71% | 83.87% |
| V2 conditional | 42 | 83.95% | 2.34% | 85.87% |
| V2 conditional | 1729 | 83.95% | 2.38% | 85.71% |
| V2 conditional | 2026 | 84.04% | 2.34% | 85.91% |
| Nested no-timing RF | 42 | 85.33% | 2.36% | 87.26% |
| Nested no-timing RF | 1729 | 85.43% | 2.37% | 87.39% |
| Nested no-timing RF | 2026 | 85.55% | 2.33% | 87.43% |
| Nested feature-selected RF | 42 | 85.33% | 2.36% | 87.26% |
| Nested feature-selected RF | 1729 | 85.43% | 2.37% | 87.39% |
| Nested feature-selected RF | 2026 | 85.55% | 2.33% | 87.43% |

| Procedure | Metric | Absolute 95% interval | Delta vs retuned RF 95% interval (pp) |
| --- | --- | --- | --- |
| Nested no-timing RF | accuracy | [91.14%, 91.51%] | [+0.675, +0.884] |
| Nested no-timing RF | precision | [97.36%, 97.64%] | [-0.074, +0.091] |
| Nested no-timing RF | recall | [85.11%, 85.74%] | [+1.347, +1.693] |
| Nested no-timing RF | f1 | [90.88%, 91.26%] | [+0.773, +0.989] |
| Nested no-timing RF | fpr | [2.22%, 2.48%] | [-0.046, +0.111] |
| Nested feature-selected RF | accuracy | [91.14%, 91.51%] | [+0.675, +0.884] |
| Nested feature-selected RF | precision | [97.36%, 97.64%] | [-0.074, +0.091] |
| Nested feature-selected RF | recall | [85.11%, 85.74%] | [+1.347, +1.693] |
| Nested feature-selected RF | f1 | [90.88%, 91.26%] | [+0.773, +0.989] |
| Nested feature-selected RF | fpr | [2.22%, 2.48%] | [-0.046, +0.111] |
| V2 conditional | accuracy | [90.38%, 90.73%] | [-0.020, +0.038] |
| V2 conditional | precision | [97.31%, 97.60%] | [-0.065, -0.001] |
| V2 conditional | recall | [83.64%, 84.29%] | [+0.005, +0.093] |
| V2 conditional | f1 | [90.02%, 90.39%] | [-0.019, +0.045] |
| V2 conditional | fpr | [2.22%, 2.48%] | [+0.002, +0.062] |

Intervals use 200 paired group-and-estimator-seed bootstrap replicates of fixed OOF predictions. Groups are resampled jointly across seeds and estimator seeds resampled, preserving repeated-row dependence. They do not include full retraining, architecture-selection/adaptive research uncertainty or new-site dependence. Absolute intervals use aggregated bootstrap confusion counts across sampled estimators; integer confusions are reported separately per seed. Three estimator seeds provide limited stochastic coverage.

## Per-family detection

Family metrics are binary detection slices, not attack-family predictions. Support is one development population, not three multiplied copies. Intervals below are conditional and not simultaneous family guarantees.

| Family | Support | Mean retuned RF recall | Mean no-timing recall | Mean feature-selected recall | Selected recall 95% interval | Selected minus RF 95% interval (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| Backdoor | 1535 | 99.15% | 99.41% | 99.41% | [99.07%, 99.74%] | [-0.065, +0.610] |
| Analysis | 1594 | 79.26% | 79.42% | 79.42% | [77.69%, 81.20%] | [-0.418, +0.712] |
| Fuzzers | 16150 | 52.07% | 56.34% | 56.34% | [55.54%, 57.17%] | [+3.740, +4.782] |
| Shellcode | 1091 | 94.41% | 95.94% | 95.94% | [94.99%, 96.76%] | [+0.546, +2.475] |
| Reconnaissance | 7522 | 99.07% | 99.26% | 99.26% | [99.02%, 99.42%] | [+0.026, +0.337] |
| Exploits | 19844 | 96.87% | 97.33% | 97.33% | [97.10%, 97.52%] | [+0.307, +0.579] |
| DoS | 3806 | 97.14% | 97.60% | 97.60% | [97.09%, 98.08%] | [+0.175, +0.771] |
| Worms | 127 | 100.00% | 100.00% | 100.00% | [100.00%, 100.00%] | [+0.000, +0.000] |
| Generic | 4181 | 99.34% | 99.49% | 99.49% | [99.25%, 99.67%] | [-0.016, +0.359] |

## Reduced-input grouped sensitivity

A separate five-fold seed 42 run groups by the 31 retained inputs before all fitting/tuning/nested selection. It refits all comparators and redoes feature/parameter selection, preventing retained-input equivalents from crossing roles. This changes memberships, so it is reported separately and never pooled with the primary fixed protocol. It is still the same source capture and is not independent validation.

| Mode | Detector | Accuracy | Precision | Recall | F1 | FPR | TN, FP, FN, TP |
| --- | --- | --- | --- | --- | --- | --- | --- |
| low | Original RF recipe | 90.50% | 97.55% | 83.77% | 90.14% | 2.26% | 50,717, 1,173, 9,062, 46,788 |
| low | Retuned RF | 90.75% | 97.40% | 84.40% | 90.44% | 2.43% | 50,630, 1,260, 8,711, 47,139 |
| low | V1 hybrid recipe | 90.18% | 96.82% | 83.80% | 89.84% | 2.96% | 50,355, 1,535, 9,049, 46,801 |
| low | V2 conditional | 90.75% | 97.38% | 84.42% | 90.44% | 2.45% | 50,621, 1,269, 8,702, 47,148 |
| low | Nested no-timing RF | 91.56% | 97.40% | 86.01% | 91.35% | 2.47% | 50,609, 1,281, 7,815, 48,035 |
| low | Nested feature-selected RF | 91.56% | 97.40% | 86.01% | 91.35% | 2.47% | 50,609, 1,281, 7,815, 48,035 |

| Detector | Recall @1% FPR | Recall @3% FPR | Recall @5% FPR | FPR @90% recall | FPR @95% recall |
| --- | --- | --- | --- | --- | --- |
| Original RF recipe | 37.06% | 85.02% | 88.40% | 5.95% | 8.91% |
| Retuned RF | 77.18% | 86.03% | 90.64% | 4.64% | 8.42% |
| V1 hybrid recipe | 28.33% | 83.86% | 86.70% | 7.32% | 10.84% |
| V2 conditional | 77.17% | 85.98% | 90.63% | 4.61% | 8.47% |
| Nested no-timing RF | 78.52% | 87.57% | 91.70% | 4.03% | 7.76% |
| Nested feature-selected RF | 78.52% | 87.57% | 91.70% | 4.03% | 7.76% |

| Supported family | Strict selected minus retuned recall (pp) | Support |
| --- | --- | --- |
| Analysis | +0.941 | 1594 |
| Backdoor | +0.521 | 1535 |
| DoS | +0.447 | 3806 |
| Exploits | +0.428 | 19844 |
| Fuzzers | +4.594 | 16150 |
| Generic | -0.024 | 4181 |
| Reconnaissance | +0.173 | 7522 |
| Shellcode | +1.467 | 1091 |
| Worms | +0.787 | 127 |

## Investigation usefulness and analyst workload

All queues exclude immediate alerts. Normal-calibration budgets 0.1/0.25/0.5/1% are fractions of all tuning normals after removing alerts. The separate 0.5% total-case budget uses the eligible score distribution without attack labels. Ties cannot exceed calibration quota; actual evaluation counts can differ. Comparing only attacks queued would ignore benign workload and the background attack fraction among RF nonalerts.

| Calibration budget | Method | Cases | RF-missed attacks | Normal cases | Precision | RF miss recovery | Cases/1000 flows | Enrichment vs random nonalerts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cases_0.005 | Global IF | 573 | 35 | 538 | 6.11% | 0.43% | 5.32 | 0.44× |
| cases_0.005 | RF review + service IF | 1043 | 424 | 619 | 40.65% | 5.18% | 9.68 | 2.92× |
| cases_0.005 | RF score review | 460 | 349 | 111 | 75.87% | 4.26% | 4.27 | 5.45× |
| cases_0.005 | Service IF | 590 | 81 | 509 | 13.73% | 0.99% | 5.48 | 0.99× |
| cases_0.005 | Service IF beyond RF review | 583 | 75 | 508 | 12.86% | 0.92% | 5.41 | 0.92× |
| normal_0.005 | Global IF | 310 | 20 | 290 | 6.45% | 0.24% | 2.88 | 0.46× |
| normal_0.005 | RF review + service IF | 1498 | 958 | 540 | 63.95% | 11.70% | 13.90 | 4.60× |
| normal_0.005 | RF score review | 1182 | 910 | 272 | 76.99% | 11.11% | 10.97 | 5.53× |
| normal_0.005 | Service IF | 326 | 58 | 268 | 17.79% | 0.71% | 3.03 | 1.28× |
| normal_0.005 | Service IF beyond RF review | 316 | 48 | 268 | 15.19% | 0.59% | 2.93 | 1.09× |

Counts above are canonical seed 42 observations. All seeds, budgets and per-fold family counts are retained in the queue CSV/JSON evidence. Service IF beyond review excludes cases already sent to RF score review; the union deduplicates both. No investigation catch erases an immediate miss. Any analyst time projection would require an explicit time/case assumption; no actual SOC analyst throughput was measured.

![Investigation workload](queue_workload.png)

### If investigation cases were immediate alerts

This is a diagnostic promotion of the already registered queues, with no new cutoff fitting. Compare its measured confusion counts with the tuning-frozen RF ladder at the same realized FPR. The RF comparison recall is interpolated, so it has no integer confusion matrix. A queue that prioritizes interesting anomalies does not automatically justify attack alerts or automated containment.

| Promoted queue | Budget | Actual recall | Actual FPR | FP | Misses | RF interpolated recall at same FPR |
| --- | --- | --- | --- | --- | --- | --- |
| Global IF | cases_0.005 | 85.40% | 3.40% | 1762 | 8156 | 88.27% |
| RF score review | cases_0.005 | 85.96% | 2.57% | 1335 | 7842 | 86.00% |
| Service IF | cases_0.005 | 85.48% | 3.34% | 1733 | 8110 | 88.13% |
| Global IF | normal_0.005 | 85.37% | 2.92% | 1514 | 8171 | 87.05% |
| RF score review | normal_0.005 | 86.96% | 2.88% | 1496 | 7281 | 86.95% |
| Service IF | normal_0.005 | 85.44% | 2.88% | 1492 | 8133 | 86.93% |

### Prevalence and workload sensitivity

The benchmark has a much larger attack fraction than ordinary traffic may have. The following is a hypothetical prior-shift calculation assuming class-conditional queue rates transfer unchanged. It is not measured operational performance or independent validation; changes in traffic/attack mix can invalidate it.

| Queue | Assumed input attack prevalence | Projected queue precision | Projected cases/1000 flows |
| --- | --- | --- | --- |
| RF score review | 0.10% | 0.31% | 5.25 |
| RF score review | 1.00% | 3.04% | 5.35 |
| RF score review | 5.00% | 14.06% | 5.79 |
| Service IF | 0.10% | 0.02% | 5.16 |
| Service IF | 1.00% | 0.20% | 5.12 |
| Service IF | 5.00% | 1.05% | 4.96 |
| Service IF beyond RF review | 0.10% | 0.02% | 5.16 |
| Service IF beyond RF review | 1.00% | 0.17% | 5.12 |
| Service IF beyond RF review | 5.00% | 0.87% | 4.95 |

## Exact frozen model and inference artifact

Final architecture: `rf_feature_selected`; selected configuration `drop_timing__rf_leaf2`. Final fitting rows **86,115**, separate calibration rows **21,625**. Inner selection uses only final fitting groups. Final calibration is not a performance estimate. RF training uses 4 workers; the stored inference forest uses 1 worker for deterministic summation.

Alert features, in fitted order:

```json
[
  "proto",
  "service",
  "state",
  "spkts",
  "dpkts",
  "sbytes",
  "dbytes",
  "sttl",
  "dttl",
  "sload",
  "dload",
  "sloss",
  "dloss",
  "swin",
  "dwin",
  "smean",
  "dmean",
  "trans_depth",
  "response_body_len",
  "ct_srv_src",
  "ct_state_ttl",
  "ct_dst_ltm",
  "ct_src_dport_ltm",
  "ct_dst_sport_ltm",
  "ct_dst_src_ltm",
  "is_ftp_login",
  "ct_ftp_cmd",
  "ct_flw_http_mthd",
  "ct_src_ltm",
  "ct_srv_dst",
  "is_sm_ips_ports"
]
```

Excluded explicit timing group:

```json
[
  "dur",
  "rate",
  "sinpkt",
  "dinpkt",
  "sjit",
  "djit",
  "tcprtt",
  "synack",
  "ackdat"
]
```

The name no-timing means removal of the registered nine-field group only. Retained sload/dload are time-derived load measures, and ct_* counters still require connection-history semantics. This is not a time-free or stateless extractor, and TTL is retained.

Exact RF parameters:

```json
{
  "bootstrap": true,
  "ccp_alpha": 0.0,
  "class_weight": null,
  "criterion": "gini",
  "max_depth": 20,
  "max_features": 0.5,
  "max_leaf_nodes": null,
  "max_samples": 0.85,
  "min_impurity_decrease": 0.0,
  "min_samples_leaf": 2,
  "min_samples_split": 2,
  "min_weight_fraction_leaf": 0.0,
  "monotonic_cst": null,
  "n_estimators": 200,
  "n_jobs": 1,
  "oob_score": false,
  "random_state": 42,
  "verbose": 0,
  "warm_start": false
}
```

| Mode | RF attack cutoff | Immediate IF cutoff | RF review cutoff | Service IF queue rank cutoff |
| --- | --- | --- | --- | --- |
| low | 0.74225 | 2.0 | 0.7141649689767445 | 0.9953020134228188 |
| balanced | 0.5123262296214424 | 2.0 | 0.4997332653553418 | 0.9948078920041536 |
| maximum | 0.16527839667860356 | 2.0 | 0.14026167367562206 | 0.9946308724832215 |

Service IF features: `['dur', 'proto', 'service', 'state', 'spkts', 'dpkts', 'sbytes', 'dbytes', 'rate', 'sload', 'dload', 'sloss', 'dloss', 'sinpkt', 'dinpkt', 'sjit', 'djit', 'swin', 'dwin', 'tcprtt', 'synack', 'ackdat', 'smean', 'dmean']`. Spec: `{'id': 'service_if', 'features': 'behavior', 'n_estimators': 200, 'max_samples': 512, 'context': 'service'}`. Supported normal-reference services: `['none', 'dns', 'http', 'ftp-data', 'smtp', 'ssh', 'ftp']`. Contexts require 400 normal fitting rows and 100 normal reference rows, with global fallback. Enabling this optional model requires **40** union inputs; alert-only RF requires **31**. Normal ranks are not attack probabilities. Missing/nonfinite fields are rejected, not imputed to zero.

Exact global/local IF estimator parameters, effective sampling caps, normal-reference sizes and encoded RF column names are documented in fitted_component_parameters.json. Fitted scaling/category/reference arrays are preserved exactly inside the frozen inference artifact.

Canonical runtime freeze: `e7b2a0b7dfa9dec4fe12d5c14ede2b1aa2e3ca96a4f17b9efe9b4efc04a8355e` at `2026-12-07T14:13:53.404001+00:00`. Research-parent freeze: `candidate_freeze.json`. Inference artifact: `data/processed/final-selection-2026-12-07/final/runtime_bundle.joblib`; SHA256 `295bb0f359967cae14cc87ed785a2e2230cb2966a920345372181ff0f830e5c8`. The runtime snapshot covers the artifact, exact configuration, thresholds, selection evidence, minimal inference source and parent freeze. `verify_snapshot` rejects changed inputs before deserializing the model.

Runtime checks: `{'rows': 144, 'synthetic_unseen_service_rows': 2, 'modes': ['low', 'balanced', 'maximum'], 'research_wrapper_parity': True, 'application_runtime_parity': True, 'xgboost_required': False, 'training_module_imported_in_runtime': False, 'automatic_response': False, 'scope': 'Contract/serialization checks on development feature examples and two synthetic fallback examples; not an independent performance evaluation.'}`. The unchanged application Python environment loaded and executed the pure inference bundle without XGBoost or research training modules. Default mode is Low; RF review and service investigation are disabled by default. With both enabled, priority is immediate alert, then RF review, then nonoverlapping service investigation. No automatic response is implemented. This is an experimental adapter contract, not a silent replacement of the existing release.

## Independent validation data availability

No compatible independent validation table is present locally. Only original UNSW development/historical CSVs and their derived artifacts are available; no independent captures were downloaded/evaluated. The historical test was not reopened for performance evaluation. The complete source assessment is independent_data_assessment.json.

The publisher identifies the larger UNSW CSVs as the source of the standard partitions; extra rows or re-extractions from that source do not establish new-capture/site independence. [UNSW source](https://research.unsw.edu.au/projects/unsw-nb15-dataset).

Independent capture candidates are publicly listed: [CIC-IDS2017](https://www.unb.ca/cic/datasets/ids-2017.html) supplies PCAP/CICFlowMeter data, and [ToN_IoT](https://research.unsw.edu.au/projects/toniot-datasets) supplies a different testbed's network captures/Zeek data. Their published extraction formats are not an audited native 31/40-input adapter. Matching field names alone would not verify units, flow direction, context windows or label alignment. This compatibility conclusion is an engineering assessment, not a cross-dataset model result.

[UQ collections](https://staff.itee.uq.edu.au/marius/NIDS_datasets/) publish NetFlow/CICFlowMeter variants with different feature formats. UNSW-derived variants retain source lineage; other-source variants may support a future common-extractor study. Publisher listings were checked, but large-file downloads and schema/extractor parity were not validated in this stage. No missing fields were zero-filled to manufacture an evaluation.

## Tests, preservation and remaining limitations

Research/backend regression results: `{'tests': 94, 'failures': 0, 'errors': 0, 'skipped': 0}`. Frontend evidence is in frontend_tests.txt. Protected pre-existing files: **701**, changed: **0**. Historical evaluations in this run: **0**. No website/model replacement, push or merge occurred.

New implementation: research/final_selection.py, final_core.py, final_model.py, final_runtime.py, final_reporting.py, research/FINAL_SELECTION.md and tests/test_final_selection.py. All new evidence is in this run's report directory; large fitting and frozen models remain Git-ignored. artifact_manifest.json hashes this evidence. [Reproduction instructions](../../research/FINAL_SELECTION.md).

The development benchmark has already guided earlier research. Fixed-fold/multiple-seed consistency and the projection-group sensitivity strengthen internal evidence but do not produce independent confirmation. Raw/encoded grouping is not capture-time, host or session separation. Rare-family intervals, conditional bootstrap assumptions, dataset prevalence, extractor portability and live alert/queue budgets remain limitations. The recommendation is controlled experimental integration only when the stated gates/checks pass; real-network deployment needs independent compatible data and a separately authorized implementation.

Separate saved-evidence verification: `{'detector_metrics': 2432, 'inner_metrics': 252, 'queue_records': 4500, 'family_metrics': 720, 'nested_splits': 63, 'verifier_source_sha256': '92627f36c37fecb388f5cd123e376879290ad9fc73797b76de8e903b84bb921d', 'primary_estimator_seeds': [42, 1729, 2026], 'projection_sensitivity_seed': 42, 'each_seed_outer_rows': 107740, 'protected_files_unchanged': 701, 'nested_feature_parameter_selection_verified': True, 'queue_calibration_quotas_verified': True, 'both_freezes_verified': True, 'historical_evaluations': 0, 'independent_validation_performed': False}`. [Verification source](verification_source.py) recomputes decisions, metrics, queue quotas, memberships and preservation from saved development evidence. Run it with the pinned research Python from the repository root; it performs no model fitting or historical evaluation.
