# SentinelAI jury questions

## Dataset and project scope

1. **What does SentinelAI do?** It detects suspicious benchmark traffic, explains decisions, and supports investigation through an offline console.
2. **How did you evaluate it?** We compared classical detectors, evaluated feature-disjoint splits and held-out families, and checked per-incident model explanations.
3. **Why report baselines?** They show how the TTL rule and the reference classifier behave on the same traffic.
4. **What is an IDS?** It monitors activity and raises alerts about patterns that may need investigation.
5. **What is a flow?** A summary of related packets, described using values such as duration, bytes, packets and timing.
6. **Where did the data come from?** UNSW Canberra created the collection in a cyber range with normal activities and synthetic attacks.
7. **How many benchmark records are there?** 175,341 official train records and 82,332 official test records.
8. **What are the v1 fit and validation sizes?** 86,115 and 21,625 rows after label-aware deduplication and the grouped split.
9. **Why remove ID?** It reflects dataset order, which correlates with labels and would not transfer to another capture.
10. **Why remove sequence numbers?** Initial TCP sequence numbers are generally randomized. Reusing them risks memorizing incidental conditions.
11. **Why use one-hot encoding?** It expresses nominal categories numerically without imposing an ordinal ranking.
12. **Why standardize when Random Forest can work without it?** The common team preprocessing also supports KNN and Logistic Regression comparisons.
13. **Are the map devices from the dataset?** No. Benchmark rows are assigned deterministically to explicitly simulated devices.

## Research protocol

14. **What is leakage?** Information crossing a modeling boundary in a way that distorts the estimate of generalization.
15. **Why did the old split contain overlap?** Deduplication used both features and labels. Feature-identical rows with different targets survived.
16. **How much overlap did you find?** In the random split, 1,617 validation rows matched fitting inputs. In the official benchmark, 8,542 test rows matched the full training partition.
17. **How does grouping fix it?** Identical cleaned inputs form a unit. The group key excludes the ID and both targets.
18. **Why report the official test?** It provides a standard benchmark alongside the feature-disjoint subset.
19. **Does strict test guarantee independence?** It removes exact matches on the cleaned feature key. Related sessions and near-duplicates can remain.
20. **Is the strict test necessarily harder?** The filter changes which flows and classes are represented. Difficulty can shift either way.
21. **Where did you tune thresholds?** Grouped validation. Both test cohorts used the frozen values.
22. **Did you train on validation after tuning?** We preserved the same fit and validation separation in the saved release.
23. **What is distribution shift?** The traffic features or label relationships change between the training and evaluation populations.
24. **Where do you see shift?** Balanced hybrid FPR rose from 10.88% on validation to 31.03% on official test.
25. **Does a fixed seed make timings reproducible?** It stabilizes data and fit choices. Throughput still depends on hardware and workload.

## Model decisions

26. **Why Random Forest?** It achieved the highest observed F1 among the configurations tested on grouped validation.
27. **Where did XGBoost do better?** It had a lower FPR and scored the validation batch faster at the common cutoff.
28. **How do Random Forest trees combine?** Each tree returns a leaf estimate. The forest averages those estimates.
29. **Why use the TTL rule?** It provides an interpretable reference and shows the strength of a benchmark-specific feature.
30. **How did the reference Random Forest compare with the rule?** It avoided 9,249 false alarms and missed 515 additional attacks on the same official test.
31. **What does Isolation Forest learn?** It learns which regions normal training data occupy. Shorter paths through random splits indicate easier isolation.
32. **Why train Isolation Forest on normals?** We want novelty relative to normal reference behavior.
33. **Why a separate preprocessor?** It ties the anomaly representation to the same normal-only training population.
34. **Why present two scores?** The supervised model learns class patterns. The anomaly model measures novelty on a different scale.
35. **How were novelty cutoffs selected?** Normal validation quantiles of 95%, 98% and 99.5% for Maximum, Balanced and Low respectively.
36. **What is a review case?** Its supervised score is close to the attack cutoff, and neither alert cutoff fired.
37. **Can the OR hybrid lower FPR at the same thresholds?** It can only add alerts. A separate change to the cutoffs may lower the total alert count.
38. **Does 0.90 mean a 90% chance of attack?** The output is an uncalibrated score. A probability interpretation requires local calibration and validation.
39. **Why omit predicted family names?** Ten-class macro F1 was about 0.48 to 0.50, with weak values for several attack families.

## Metrics and family exclusion

40. **What is FPR?** The proportion of normal flows flagged, FP/(FP+TN).
41. **What is recall?** The proportion of actual attacks flagged, TP/(TP+FN).
42. **What is precision?** The proportion of flagged flows that are actually attacks, TP/(TP+FP).
43. **What is macro F1?** F1 computed per class and averaged with equal weight per class.
44. **Why show precision–recall curves?** They reveal how detection coverage and alert quality vary across thresholds.
45. **Why project at 1% prevalence?** An alert queue can be dominated by benign flows when attacks are rare. It is a fixed-rate projection.
46. **What is excluded in each held-out fold?** One attack family and its input-identical peers are removed before fitting, preprocessing and threshold selection.
47. **Why test against normal flows as well?** The attack rows measure recall. The normal rows measure how many false alerts accompany that recall.
48. **Where did anomaly detection help?** It added 69 Fuzzers and 6 Backdoor detections. It increased false alerts in all four folds.
49. **How did the supervised model detect excluded-family examples?** Other families can share observable patterns with the held-out category.
50. **Why handpick the unfamiliar demonstration record?** The selected example illustrates the anomaly-only path. Full held-out results measure how often it occurred.
51. **Was this a real zero-day?** The evidence is from a labeled benchmark family excluded from the fit. A real zero-day claim requires independent operational evidence.

## Explanations and engineering

52. **What does positive TreeSHAP mean?** The feature moved this Random Forest score up from its reference baseline.
53. **What does global SHAP report?** The average absolute effect of each grouped feature on a sample of validation flows.
54. **Can a SHAP effect prove what caused an attack?** It describes the model's response to inputs. Investigators need separate evidence for causality.
55. **How do you explain an anomaly?** Compare the observed numeric measurements against reference intervals from normal fitting flows.
56. **How does the assistant work offline?** It routes supported questions to structured local evidence and uses plain-language templates.
57. **Why use WebSocket?** The backend can push replay snapshots to the browser without requiring repeated requests from the frontend.
58. **What survives Reset?** The current session and dashboard counters reset. Stored SQLite incidents and timelines remain available.
59. **Why omit live PCAP?** The model expects custom benchmark feature definitions. An equivalent extractor or compatible model would have to be validated.
60. **What would you validate next?** Time- and site-separated performance, local score calibration, false-alert budgets, and analyst decision quality.
61. **Is Critical a new model prediction?** No. It is an analyst triage policy for a flow that crossed both existing alert thresholds. Severity uses no ground-truth labels and changes no detection metrics.
62. **What does quarantine release do?** It removes the local run/device marker and records a release event across affected incident timelines. Inference continues throughout, with no packet blocking.
63. **Why can the map become less severe after resolution?** It displays the highest priority among unresolved device incidents. Its flow and detection totals still describe all observations in that run.
64. **Were accuracy or performance results improved?** The improvement pass preserves model artifacts, thresholds and saved evaluation. It improves reliability, evidence presentation and workflow. New application checks are separate from research metrics.
