# SentinelAI study guide

Read each example alongside the listed code. Practice the question aloud before looking at the suggested answer. The [jury question bank](jury-questions.md) provides a second rehearsal.

## 1. Packets and flows

**Intuition.** A packet carries part of a conversation. A flow summarizes a conversation observed over time.

**Technical view.** Flow identifiers commonly combine endpoint addresses, ports, and transport protocol. The benchmark supplies attributes computed from flows, including counts, timing, and sizes. The console assigns its own synthetic endpoint names.

**Our example.** A record displays `spkts` and `sbytes` for source traffic, alongside destination statistics.

**Jury question.** Can you identify the machine that produced this benchmark flow?

**Suggested answer.** The partition gives flow features. Campus names are deterministic assignments for the replay.

**Misconception.** The simulated map represents the original capture network.

**Code.** [Replay event assembly](../app/main.py) and [network page](../frontend/src/main.tsx).

## 2. Intrusion detection

**Intuition.** An IDS looks for activity that merits attention. An analyst decides what to do with the evidence.

**Technical view.** A network IDS uses observed network data. An alert is an operational signal. Incident response verifies the alert with other evidence and records actions.

**Our example.** The TTL rule flags source TTL 62 or 254. SentinelAI stores suspected attack, anomaly and review decisions.

**Jury question.** Does clicking quarantine block packets?

**Suggested answer.** It records a simulated action and changes the displayed device state.

The improved console also supports release and analyst notes. Both apply/release
events appear on every existing incident for the affected run/device. New flows
continue through the models and note an existing quarantine marker. No firewall
or operating-system action takes place. Resolving an incident leaves its device
marker in place until an explicit release.

**Misconception.** An IDS alert confirms compromise.

**Code.** [TTL rule](../src/evaluate.py) and [incident store](../app/store.py).

## 3. Dataset and network features

**Intuition.** The dataset is a collection of labeled flow summaries from a controlled cyber range.

**Technical view.** UNSW-NB15 provides an official training split of 175,341 records and a test split of 82,332. Important features include byte and packet counts, packet rate, TTL, interpacket timing, TCP handshake timing, and recent-connection counters.

**Our example.** `ct_state_ttl` measures a connection-state and TTL pattern. Its predictive usefulness may depend on how the benchmark was generated.

**Jury question.** Why might TTL overstate generalization?

**Suggested answer.** TTL reflects host defaults and routing. The range experiment tied certain values to attack labels, which may change elsewhere.

**Misconception.** A benchmark feature is a universal attack indicator.

**Code.** [First notebook](../notebooks/01_eda_and_cleaning.ipynb) and [feature names](../src/sentinel.py). [Dataset description](https://research.unsw.edu.au/projects/unsw-nb15-dataset)

## 4. Preprocessing

**Intuition.** The detector needs a consistent numeric representation of each flow.

**Technical view.** Fixed cleaning removes row ID and sequence numbers and normalizes categorical names. A train-fitted transformer one-hot encodes categories, buckets rare values, compresses skew with log1p, and standardizes numeric values.

**Our example.** The team uses `service = none` to represent an unidentified service and groups infrequent protocols.

**Jury question.** Why does Isolation Forest use its own fitted preprocessor?

**Suggested answer.** Its reference distribution, including encoding and normalization, comes from normal training data.

**Misconception.** Preprocessing parameters can be learned on the test split since the transformer does not read labels.

**Code.** [Preprocessing](../src/preprocess.py) and [model fitting](../src/sentinel_experiments.py).

## 5. Random Forest

**Intuition.** Each tree asks a series of questions about a flow. The forest combines their answers.

**Technical view.** Trees fit bootstrap samples and consider randomized features at splits. Each contributes a leaf-level class estimate. Their mean is the supervised score. The forest uses 200 trees with a maximum depth of 20.

**Our example.** A high score on a known Generic flow can reflect several features, including bytes and timing. Open the alert to see the signed contributions.

**Jury question.** Is a score of 0.9 a 90% real-world risk?

**Suggested answer.** It is an uncalibrated model score. Local data would be required to establish its probability interpretation.

**Misconception.** Random Forest produces scores only in increments of 1/200. Trees can contribute fractional leaf probabilities.

**Code.** [Model factory and inference](../src/sentinel.py).

## 6. XGBoost and classical comparisons

**Intuition.** Boosted trees are built in sequence, improving the model where previous trees made errors.

**Technical view.** XGBoost optimizes a regularized objective using additive trees. Decision Tree, KNN and Logistic Regression represent single-tree, distance-based and linear comparisons.

**Our example.** The grouped-validation Random Forest F1 was 0.9402 compared with 0.9385 for XGBoost. XGBoost had lower batch latency and slightly lower FPR.

**Jury question.** Why keep Random Forest?

**Suggested answer.** It gave the highest observed F1 among the configured models on grouped validation. Other applications may choose based on latency or FPR.

**Misconception.** A faster validation model automatically has better overall deployment performance.

**Code.** [Comparison](../src/sentinel_experiments.py).

## 7. Isolation Forest

**Intuition.** An unusual observation often takes fewer random splits to isolate.

**Technical view.** Trees recursively split randomly selected features and values. Path lengths contribute to a novelty score. Normal training and its own preprocessing establish the reference population.

**Our example.** The v1 detector fits 120 trees with up to 512 samples per tree. The application displays the negative of scikit-learn's sample score so higher values mean more unusual.

**Jury question.** Why can a benign flow be an anomaly?

**Suggested answer.** Novelty measures distance from familiar behavior in the model's representation. A legitimate change can look unusual.

**Misconception.** Isolation Forest predicts an attack label or calibrated probability.

**Code.** [Model fitting](../src/sentinel_experiments.py) and [anomaly scores](../src/sentinel.py).

## 8. Hybrid detection and thresholds

**Intuition.** Check first for evidence of an attack. If that check does not flag the flow, look for unusual behavior.

**Technical view.** A binary alert is the logical OR of the supervised cutoff and novelty cutoff. In the UI, supervised is the higher-priority label. A narrower intermediate band creates review incidents. Mode thresholds are selected from held-out validation groups.

**Our example.** Balanced uses an attack cutoff of 0.500 and anomaly cutoff near 0.618 for the full model.

**Jury question.** Can adding an anomaly signal lower false positives at fixed thresholds?

**Suggested answer.** An OR rule can only add flags at fixed thresholds. Increasing thresholds can lower the alert count across different modes.

**Misconception.** Averages of these two scores yield a meaningful probability.

**Code.** [Classification](../src/sentinel.py) and [threshold selection](../src/sentinel_experiments.py).

## 9. SHAP and anomaly explanations

**Intuition.** The supervised score starts at a baseline. Feature contributions explain how this flow moves it.

**Technical view.** TreeSHAP decomposes the class score into an expected value plus signed contributions. We combine dummy-feature contributions for the same input. Anomaly triage compares raw numeric values with normal-training percentiles separately.

**Our example.** A feature may increase a known flow's score while another decreases it. The global chart averages absolute contributions over 160 validation flows.

**Jury question.** Does the largest SHAP contribution identify the cause of an attack?

**Suggested answer.** It identifies influence on the evaluated model score for this record. A causal conclusion would require other evidence.

**Misconception.** SHAP for the supervised model explains the Isolation Forest decision.

**Code.** [Local SHAP and normal reference](../src/sentinel.py) and [global evidence](../src/sentinel_experiments.py).

## 10. Metrics and prevalence

**Intuition.** An alert can be right or wrong. A quiet decision can also be right or wrong.

**Technical view.** Recall is TP/(TP+FN), FPR is FP/(FP+TN), precision is TP/(TP+FP), and F1 is the harmonic mean of precision and recall. Macro F1 averages class-wise F1 values equally. A precision–recall curve evaluates a range of cutoffs.

**Our example.** The reference Random Forest avoided 9,249 false alarms relative to the TTL rule and missed 515 more attacks.

**Jury question.** Why can good benchmark precision be misleading?

**Suggested answer.** If attacks are rare, even a moderate FPR can produce more false alerts than correct detections.

**Misconception.** An FPR of 9% means only 9% of alerts are false.

**Code.** [Metrics and prevalence](../src/sentinel_experiments.py).

## 11. Leakage, duplicates and distribution shift

**Intuition.** A fair exam gives the model examples it has not effectively practiced on. A different network is a harder exam.

**Technical view.** Cleaned identical feature vectors are grouped before splitting. The strict test removes matches against the full official training data. Feature distributions can still differ. Near-duplicates, time, and capture-session relationships can remain.

**Our example.** The random split had 1,617 validation rows with matching cleaned features in training. Balanced hybrid FPR rose from 10.88% on grouped validation to 31.03% on the official test.

**Jury question.** Is strict test always more difficult?

**Suggested answer.** Removing rows changes class and feature composition. Feature independence is stricter, and scores can move in either direction.

**Misconception.** Exact input disjointness establishes independence at the network or capture level.

**Code.** [Grouping and strict filtering](../src/sentinel_experiments.py).

## 12. Previously unseen families

**Intuition.** Hide an attack family while the detector learns, then see what it recognizes.

**Technical view.** Leave-one-family-out fits preprocessing and thresholds after removing the family and feature-identical peers. Evaluate supervised, anomaly and hybrid against the same family and normals in strict test.

**Our example.** On 5,801 Fuzzers rows, anomaly alerting added 69 detections and 944 normal alerts. The demo uses a record from this measured disagreement set.

**Jury question.** Why could the Random Forest still detect some Fuzzers?

**Suggested answer.** Other attack families can share patterns that generalize to this family.

**Misconception.** A withheld benchmark category is a verified real-world zero-day.

**Code.** [Held-out loop and replay selection](../src/sentinel_experiments.py).

## 13. Backend, frontend and replay

**Intuition.** The backend runs the models and stores evidence. The frontend lets an analyst act on that evidence.

**Technical view.** FastAPI validates control requests, runs scores on a replay loop, and sends snapshots over WebSocket. React renders state and makes API requests. SQLite transactions record incidents and their state transitions.

**Our example.** Select Mixed benchmark traffic. The TTL rule and hybrid detector both score each recorded row as it is read.

**Jury question.** What does Reset do?

**Suggested answer.** It stops replay and starts a fresh session with default settings. Previous incident records remain in Reports & History.

**Misconception.** The history represents alerts from a live university network.

**Code.** [Backend and replay](../app/main.py), [SQLite store](../app/store.py), and [frontend](../frontend/src/main.tsx).

## 14. Offline assistant and limitations

**Intuition.** The assistant turns evidence already in the system into a short answer.

**Technical view.** It routes supported question forms to stored incident fields, model evidence, replay counters, or validated experiment results. If the question falls outside those forms, it lists supported topics.

**Our example.** “Why was this connection flagged?” retrieves the incident's two scores and a relevant attribution or reference-range comparison.

**Jury question.** What should happen before production use?

**Suggested answer.** Validate compatible live features, test on additional networks using time-separated splits, calibrate on local validation, and measure detection workloads and analyst response.

**Misconception.** The assistant detects attacks or can answer every cybersecurity question.

**Code.** [Assistant endpoint](../app/main.py) and [research limitations](academic-report.md).
