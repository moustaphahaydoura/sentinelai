# SentinelAI architecture and data flow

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
