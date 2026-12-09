# SentinelAI architecture and data flow

## Optional experimental integration

V1 remains the default. The runtime engine adapter also loads the hash-frozen
31-feature RF candidate without fitting or threshold changes. Its RF produces
immediate attack alerts. Optional RF-score review and service-specific IF cases
enter separate investigation queues; priority is alert, RF review, then anomaly
investigation. Queues are off initially, never erase immediate misses, and never
trigger automatic containment. IF requires the original 40-feature union.

Each incident retains its engine/version and detection settings, so its SHAP
explanation uses the recorded RF after model switching. V1 normal percentile bands
are not reused for the experimental artifact. Both available engines score each
replayed flow; only the selected engine writes incidents. Settings changes start
a fresh run while preserving history; Reset restores V1.

The new Laboratory comparison reads preserved grouped-development fold results.
The existing historical panels describe V1. Development procedures were refitted
within folds and are not direct evaluations of the final fitted weights. The
experimental architecture has no compatible independent validation or new
historical-test evaluation. Neither engine provides live network protection.

The original diagrams and historical results below describe the preserved V1
pipeline. See the integration report for tests and exact runtime boundaries.

## Application architecture

```mermaid
flowchart LR
    UI["React console and offline assistant"] -->|"HTTP controls and queries"| API["FastAPI"]
    API -->|"WebSocket state"| UI
    REPLAY["Seeded benchmark replay"] --> API
    API --> ML["Versioned preprocessing and detection models"]
    API --> DB[("SQLite / Incidents and timeline")]
    API --> EVID["Saved experiments"]
```

## Data pipeline

```mermaid
flowchart LR
    R["Official training CSV"] --> C["Team cleaning and label-aware deduplication"]
    C --> G["Group by cleaned input features"]
    G --> TR["Training groups"]
    G --> VA["Validation groups"]
    TR --> RF["Fit supervised model and preprocessing"]
    TR --> IF["Fit anomaly model and preprocessing on normal flows"]
    VA --> M["Select thresholds"]
    RF --> M
    IF --> M
    M --> T["Frozen official and feature-disjoint evaluation"]
    TEST["Official test CSV"] --> T
    T --> S["Saved results and replay fixtures"]
```

## Decision flow

```mermaid
flowchart TD
    F["Recorded flow"] --> RF["Random Forest score"]
    F --> IF["Isolation Forest score"]
    RF --> R{"Attack cutoff crossed?"}
    IF --> R
    R -->|"Yes"| K["Suspected attack"]
    R -->|"No"| A{"Anomaly cutoff crossed?"}
    A -->|"Yes"| N["Anomaly for investigation"]
    A -->|"No"| B{"Review cutoff crossed?"}
    B -->|"Yes"| U["Needs review"]
    B -->|"No"| O["Normal"]
    K --> I["Persist incident"]
    N --> I
    U --> I
    I --> E["Open incident for TreeSHAP and normal-traffic comparison"]
```

Review-band decisions appear in the incident queue. Binary detection metrics treat them as non-alerts. Campus identity assignment affects presentation and incident state only.

## Analyst triage and response

The frozen model decision feeds a separate, deterministic analyst priority policy:
Critical when both alert thresholds cross, High for supervised-only alerts,
Medium for anomaly-only alerts, and Low for review-band cases. The policy never
uses benchmark ground truth and does not change the research metrics.

SQLite retains notes, forward status transitions, and simulated quarantine apply
and release events. A device action is recorded on all its existing incidents in
that run. Future incidents record an existing marker. Replay scoring continues.
The map derives active priority from unresolved incidents, while historical
detection counts remain available after resolution. Paginated search and totals
share one read transaction. HTTP snapshots supplement WebSocket reconnection.
