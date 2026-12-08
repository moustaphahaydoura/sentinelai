# An Explainable Hybrid Machine Learning System for Network Intrusion Detection and Interactive Threat Monitoring

**Alaa Mansour · Moustafa Haydoura · Wassim Fawaz · Asmaa Al Ali**

Final-year Computer Science project, supervised by Dr. Mohammad Kobaissi

## Abstract

SentinelAI is an offline security operations console for network intrusion detection using UNSW-NB15. It combines a supervised Random Forest, a normal-only Isolation Forest, and TreeSHAP explanations. We evaluated the official benchmark test set and a subset disjoint from the training data by cleaned input features. On the official test, the reference Random Forest reduced the false-positive rate from 51.83% to 26.84% against the source time-to-live (TTL) rule. Recall declined from 99.81% to 98.67%. In the held-out Fuzzers experiment, combining anomaly and supervised alerts raised recall from 46.97% to 48.16% and increased the false-positive rate from 7.05% to 9.71%. The console shows each detector's score and supporting evidence during incident investigation.

## 1. Research questions

We asked whether supervised learning could reduce false alarms relative to a simple rule, whether novelty scoring could identify attacks the supervised detector misses, and how a local explanation could help an analyst interpret a score. The experiments use shared preprocessing, a TTL rule, supervised model comparisons, ablations, and a multiclass feasibility study.

The TTL baseline flags source TTL values 62 and 254. It is intentionally simple and exposes the strength of a benchmark shortcut. A positive result against it measures improvement over this rule on these data. The baseline does not represent the capabilities of every rule-based intrusion detection system.

## 2. Data and evaluation design

UNSW-NB15 combines normal and synthetic malicious behavior recorded in a cyber range. Its official training and test partitions contain 175,341 and 82,332 flows. The feature table represents activity through duration, protocol, bytes, packet counts, load, timing, TTL, and recent-connection counters. The benchmark split provided to the team omits endpoint identities and original capture timestamps. [UNSW-NB15 dataset](https://research.unsw.edu.au/projects/unsw-nb15-dataset)

Cleaning normalizes labels, clips binary flags, and removes the ID and two TCP sequence-number columns. Preprocessing one-hot encodes categories, log-transforms skewed numeric features, and standardizes numeric groups. The supervised transform learns from its training rows. The anomaly transform learns from normal training rows.

A random training and validation split contained 1,617 validation rows whose cleaned input features also appeared in training. We grouped rows using cleaned inputs, excluding labels and categories from the grouping key. Feature-identical groups stay together even when labels disagree. The seed-42 split retained 86,115 fitting rows and 21,625 validation rows, with zero overlap on this key. The official test included 8,542 rows with feature-identical peers in the official training partition. The strict test removes them and leaves 73,790 rows, including 38,263 attacks. This test measures generalization on disjoint cleaned rows and changes the composition of the test population. Near-duplicates, related sessions, and overlaps after categorical encoding can remain.

## 3. Detection models and operating points

The primary supervised model is a 200-tree, depth-20 Random Forest fitted on grouped data. At the common 0.5 validation cutoff it achieved F1 0.9402 and FPR 8.89%. XGBoost achieved F1 0.9385 and FPR 8.67%, with a lower measured batch scoring time. Decision Tree, KNN and Logistic Regression attained F1 0.9243, 0.9278 and 0.9154. We selected Random Forest for its validation F1 in this comparison. [Random Forests](https://doi.org/10.1023/A:1010933404324) · [XGBoost](https://doi.org/10.1145/2939672.2939785)

The Isolation Forest uses 120 trees trained on normal traffic and a maximum of 512 sampled records per tree. Higher displayed values of the negated score indicate greater novelty. This score is distinct from the Random Forest's uncalibrated attack score. In the combined policy, a supervised threshold crossing takes priority, followed by an anomaly threshold crossing and then an intermediate review band. An anomaly indicates unusual features and warrants investigation. A review-band record enters the queue without counting as a binary positive in the research metrics. [Isolation Forest](https://doi.org/10.1109/ICDM.2008.17)

Maximum detection uses an attack threshold of 0.375 and anomaly threshold of 0.549755. Balanced uses 0.500 and 0.618269. Low false alarms uses 0.775 and 0.651816. The anomaly thresholds come from the 95th, 98th and 99.5th percentiles of normal validation scores. The supervised settings use a validation-only threshold search with recall and false-positive constraints for the two extreme modes and F1 for Balanced.

An isotonic calibration probe was fitted using grouped validation labels only. On the official test, Brier loss was 0.07907 before calibration and 0.08077 after it. On the strict test it was 0.08446 and 0.08609. Lower Brier loss is better. The console uses the uncalibrated Random Forest score.

## 4. Results and interpretation

The reference Random Forest produced 9,929 false positives and 602 false negatives. The TTL rule produced 19,178 false positives and 87 false negatives. Both used the same official test flows. Their F1 values were 0.8947 and 0.8245, respectively. The forest's lower recall matters in an environment where a missed attack has a high consequence.

The ablations and multiclass scores reproduced to rounding precision. The reference classical validation table showed a maximum absolute metric difference of 0.000627 on rerun. The evaluation files contain the reference and rerun values.

For v1 hybrid Balanced, grouped validation recall was 95.83% and FPR was 10.88%. Official test recall was 98.63% while FPR rose to 31.03%. Strict test recall was 98.42% and FPR was 28.73%. The Low false alarms mode brought FPR down to 9.44% on the official test and 9.47% on the strict subset. Recall was 92.56% and 91.26% on those two partitions. The changes from validation to test are consistent with differences in traffic distributions. They also show why a threshold that meets a validation budget needs a new check on the target network.

At 1% prevalence, strict Low false alarms scores imply about 938 false alarms per 10,000 flows and about 8.9% alert precision if recall and false-positive rates hold. This calculation reweights fixed conditional rates. It does not measure the performance of a real network with 1% attacks.

## 5. Held-out attack families

Each fold excludes the named family and feature-identical peers from the official training data before grouping, fitting, preprocessing, or selecting thresholds. The evaluation uses the strict test subset containing normal flows and the excluded family. All detectors in a fold see the same evaluation records. The selected Fuzzers demonstration loads its own frozen family-excluded model.

- **Analysis, 552 attack flows.** Supervised and hybrid both reached 98.37% recall. The anomaly detector added 950 false alerts.
- **Backdoor, 579 attack flows.** Recall increased from 98.79% to 99.83%, capturing 6 additional attacks at the cost of 870 additional false alerts.
- **Fuzzers, 5,801 attack flows.** Recall increased from 46.97% to 48.16%, capturing 69 additional attacks at the cost of 944 additional false alerts.
- **Reconnaissance, 2,358 attack flows.** Supervised and hybrid both reached 98.52% recall. The anomaly detector added 916 false alerts.

Each evaluation used 35,527 normal flows. Binary supervised learning detects many excluded-family examples without the anomaly component, likely because several attack families share discriminating observable traits. The four folds measure generalization to known benchmark categories withheld during training. A demonstration subset deliberately illustrates one observed disagreement. Performance claims come from the complete held-out folds.

## 6. Explanations and analyst workflow

TreeSHAP distributes the difference between the Random Forest's baseline and the individual attack score over the encoded features. Contributions for expanded categorical features are summed back to the source feature. Signed contributions show which measurements pushed the score up or down. Global importance averages the absolute grouped contributions over 160 grouped-validation flows. The test suite verifies the additive relationship for both model profiles. SHAP explains the model's behavior. Correlations and benchmark artifacts limit causal interpretation. [SHAP](https://proceedings.neurips.cc/paper/2017/file/8a20a8621978632d76c43dfd28b67767-Paper.pdf) · [TreeSHAP](https://arxiv.org/abs/1802.03888)

For anomaly evidence, the console shows observed numeric features outside the 5th–95th percentile reference interval of normal training flows. These comparisons are descriptive and can miss relationships between features. The assistant draws from the incident, measured results, or current replay counters. No analyst user study was conducted, so the evidence supports an implemented workflow and verifiable explanations. Analyst productivity remains an open research question.

## 7. Deployment and limitations

FastAPI provides replay controls and streams state to a React console. SQLite stores flagged flows, status transitions, and simulated quarantine. The dashboard exposes measured detector time. Detailed TreeSHAP is computed on first incident access and cached. Benchmark replay runs with packaged models and requires no network connection after installation.

The improved console adds a deterministic analyst triage policy without changing
model predictions: Critical denotes both alert cutoffs crossed, High a supervised
alert alone, Medium an anomaly-only alert and Low a review-band decision. These
labels express investigation priority rather than calibrated compromise risk.
Analyst notes and reversible simulated quarantine are recorded in incident
timelines. Resolving an incident updates active device priority, while replay
counts retain the historical observations. History supports device, priority,
decision, run and timestamp filters with matching CSV exports. HTTP snapshot
fallback and retry states improve demonstration recovery. These engineering
features have automated workflow checks, but no analyst user study establishes a
productivity or security-outcome improvement.

In the original release benchmark across 60 mixed replay flows on the test laptop, warmed median detector time was 123 ms and median scoring-to-storage pipeline time was 133 ms. The measured pipeline processed 6.92 flows per second before replay pacing. Median uncached TreeSHAP time was 1.61 seconds. A separate original real WebSocket run of the mixed sequence at 8× streamed 60 results at 5.21 flows per second, with its first scored update arriving after 225 ms. These historical measurements depend on workload and hardware. The improved application's rehearsal is recorded separately in `reports/application-verification.json`; it does not replace the saved model evaluation or establish a new throughput claim.

The multiclass models reached macro F1 of 0.480 and 0.499 on the official test, including weak Analysis and Backdoor scores. The console therefore withholds family predictions. Known labels can be displayed as benchmark ground truth.

The benchmark's feature definitions include custom Argus and Bro-derived variables and recent-connection counts. A standard Zeek connection log does not supply the complete, definition-matched schema. A real ingestion path would need a verified feature extractor or a retrained model with a compatible dataset. Before field use, collect representative authorized traffic, evaluate by time and site, estimate local alarm budgets, and test calibration. The console's university topology, device identities, and quarantine are simulated.

## 8. Conclusion

Random Forest is the primary detector. The feature-disjoint validation split controls exact input overlap, and the two test sets show how results vary with the traffic evaluated. Isolation Forest recovered some attacks missed by supervised detection in two folds and increased false alarms in all four. The console provides TreeSHAP contributions for the attack score and normal-traffic reference intervals for investigating unusual measurements.

## Research extension

**Scope of this separate study.** The figures in this section belong to the
uncertainty-aware/NetFlow work and its named models and protocols. They are not
RF31 development-CV metrics or an evaluation of the frozen integrated RF31
weights. The console keeps the two research views separately labelled; the
selected runtime remains V1 by default. NetFlow's schema and cross-domain study
do not establish compatible independent validation of RF31. Original timing
measurements above remain historical. No studies were rerun for integration.


The preserved UNSW-NB15 work established the rule and Random Forest baselines. SentinelAI's research extension introduces separate predictor-grouped stages for fitting, calibration, fusion and threshold selection. It adds calibrated boosting, benign-only anomaly and reconstruction models, all nine attack-family exclusions, entropy-based review and a portable evaluation on separate NetFlow v3 networks.

The selected LightGBM reduced the historical official-test false-positive rate from 26.84% to 17.74% with 97.52% attack recall. On the same revised protocol, the re-fitted Random Forest reached 20.81% FPR and 97.39% recall. Across the family folds, OR fusion reduced average test FPR from 15.49% to 3.91% at the cost of excluded-family recall, which fell from 91.49% to 62.87%. The external results showed that the operating thresholds were sensitive to the network environment and feature definitions. The evaluation lab illustrates these trade-offs with saved benchmark flows, and the packaged replay continues to provide per-incident explanations.

The results support an uncertainty-aware research prototype and motivate a separate operating point for human review. They leave the under-10% false-positive target at 95% recall and reliable cross-network transport unresolved. [Methods and interpretation](../docs/robust-ids.md) · [Literature comparison](../docs/ids-literature.md) · [Experimental evidence](../reports/robust-ids/pilot.json)

## References

1. Moustafa, N., and Slay, J. (2015). UNSW-NB15, a comprehensive data set for network intrusion detection systems. MilCIS. [IEEE](https://ieeexplore.ieee.org/document/7348942)
2. Moustafa, N., and Slay, J. (2016). The evaluation of Network Anomaly Detection Systems. Information Security Journal. [Taylor & Francis](https://doi.org/10.1080/19393555.2015.1125974)
3. Moustafa, N., et al. (2017). Novel geometric area analysis technique for anomaly detection using trapezoidal area estimation on large-scale networks. IEEE Transactions on Big Data. [IEEE](https://ieeexplore.ieee.org/document/7948715)
4. Moustafa, N., Creech, G., and Slay, J. (2017). Big Data Analytics for Intrusion Detection System. Springer. [Springer](https://doi.org/10.1007/978-3-319-59439-2_5)
5. Sarhan, M., Layeghy, S., Moustafa, N., and Portmann, M. (2020). NetFlow datasets for machine learning-based network intrusion detection systems. BDTA. [Author preprint](https://arxiv.org/abs/2011.09144)
6. Breiman, L. (2001). Random Forests. Machine Learning. [Springer](https://doi.org/10.1023/A:1010933404324)
7. Chen, T., and Guestrin, C. (2016). XGBoost. KDD. [ACM](https://doi.org/10.1145/2939672.2939785)
8. Liu, F. T., Ting, K. M., and Zhou, Z.-H. (2008). Isolation Forest. ICDM. [IEEE](https://doi.org/10.1109/ICDM.2008.17)
9. Lundberg, S. M., and Lee, S.-I. (2017). A Unified Approach to Interpreting Model Predictions. NeurIPS. [Proceedings](https://proceedings.neurips.cc/paper/2017/file/8a20a8621978632d76c43dfd28b67767-Paper.pdf)
10. Lundberg, S. M., et al. (2018). Consistent Individualized Feature Attribution for Tree Ensembles. [Author preprint](https://arxiv.org/abs/1802.03888)

**Reproducible evidence.** [Evaluation](../reports/sentinel-v1/evaluation.json) · [Baseline audit](../reports/sentinel-v1/legacy_audit.json) · [Runtime measurements](../reports/sentinel-v1/benchmark.json) · [Methodology notebook](../notebooks/04_sentinelai_evaluation.ipynb)
