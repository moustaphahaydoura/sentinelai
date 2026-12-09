"""Typed offline experimental detector; no application deployment or real response."""
import numpy as np
import pandas as pd
from research.final_core import alerts, rf_scores, queue_flags
from research.opt_training import if_scores
from src.preprocess import CATEGORICAL


class ExperimentalDetector:
    def __init__(self, rf, global_if, service_if, service_reference, policies, queues, metadata):
        self.rf, self.global_if = rf, global_if
        self.service_if, self.service_reference = service_if, service_reference
        self.policies, self.queues, self.metadata = policies, queues, metadata

    @property
    def alert_features(self):
        return list(self.rf["columns"])

    def predict(self, frame, mode="low", review=False, service_investigation=False):
        if mode not in self.policies: raise ValueError("Unknown operating mode")
        if not isinstance(frame, pd.DataFrame): raise TypeError("A cleaned feature DataFrame is required")
        needed = set(self.alert_features)
        if self.policies[mode]["kind"] != "scalar": needed.update(self.global_if["columns"])
        if service_investigation: needed.update(self.service_if["columns"])
        missing = sorted(needed - set(frame.columns))
        if missing: raise ValueError("Missing required features: " + ", ".join(missing))
        if frame[list(needed)].isna().any().any(): raise ValueError("Missing feature values")
        numeric = [c for c in needed if c not in CATEGORICAL]
        if not np.isfinite(frame[numeric].to_numpy(dtype=float)).all(): raise ValueError("Nonfinite numeric features")
        r = rf_scores(self.rf, frame)
        n = None
        if self.policies[mode]["kind"] != "scalar":
            from research.opt_training import raw_if
            n = raw_if(self.global_if["global"], frame, self.global_if["columns"])
        immediate = alerts(self.policies[mode], r, n)
        review_flags = queue_flags(r, self.queues[mode]["rf_review"], immediate) if review else np.zeros(len(frame), bool)
        anomaly = np.zeros(len(frame), bool)
        novelty = None
        if service_investigation:
            novelty = if_scores(self.service_if, self.service_reference, frame)
            anomaly = queue_flags(novelty, self.queues[mode]["service_if"], immediate) & ~review_flags
        return {"attack_score": r, "alert": immediate, "review": review_flags,
                "anomaly_investigation": anomaly, "normal_reference_rank": novelty,
                "score_is_calibrated_attack_probability": False, "automatic_response": False}
