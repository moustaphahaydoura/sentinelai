"""Shared SentinelAI inference, threshold decisions and model explanations."""
from hashlib import sha256
from pathlib import Path
import json
import time

import joblib
import numpy as np
import pandas as pd
import shap

from src.evaluate import rule_baseline
from src.preprocess import TARGETS


ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "models" / "sentinel-v1"
RESULTS = ROOT / "reports" / "sentinel-v1"
MODES = ("maximum", "balanced", "low")
FEATURES = {
    "sttl": "Source time to live", "dttl": "Destination time to live",
    "ct_state_ttl": "Connections with similar state and TTL",
    "dur": "Flow duration (s)", "sbytes": "Source bytes", "dbytes": "Destination bytes",
    "sload": "Source bits per second", "dload": "Destination bits per second",
    "spkts": "Source packets", "dpkts": "Destination packets", "rate": "Packet rate",
    "tcprtt": "TCP round-trip time", "ackdat": "SYN-ACK to ACK time",
    "synack": "SYN to SYN-ACK time", "proto": "Protocol", "service": "Service",
    "state": "Connection state", "smean": "Mean source packet size",
    "ct_srv_dst": "Recent connections to the same destination and service",
}


def classification(score, anomaly, limits):
    if score >= limits["attack"]:
        return "known"
    if anomaly >= limits["anomaly"]:
        return "anomaly"
    if score >= limits["review"]:
        return "review"
    return "normal"


def forest(seed=42):
    from sklearn.ensemble import RandomForestClassifier

    return RandomForestClassifier(n_estimators=200, max_depth=20, n_jobs=4, random_state=seed)


def anomaly_scores(bundle, features):
    return -bundle["isolation"].score_samples(bundle["normal_pre"].transform(features))


def source_feature(encoded):
    feature = encoded.split("__", 1)[-1]
    if encoded.startswith("cat__"):
        return feature.split("_", 1)[0]
    return feature


def aggregate_shap(names, values):
    grouped = {}
    for name, contribution in zip(names, values, strict=True):
        key = source_feature(name)
        grouped[key] = grouped.get(key, 0.0) + float(contribution)
    return grouped


class Engine:
    def __init__(self, release=RELEASE):
        self.manifest = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
        self.bundles = {}
        self.explainers = {}
        for filename, digest in self.manifest["checksums_sha256"].items():
            if sha256((release / filename).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Model release checksum mismatch for {filename}")
        for profile, artifact in self.manifest["profiles"].items():
            bundle = joblib.load(release / artifact)
            bundle["model"].n_jobs = 1
            self.bundles[profile] = bundle
            self.explainers[profile] = shap.TreeExplainer(bundle["model"], feature_perturbation="tree_path_dependent")

    def predict(self, row, mode, profile):
        started = time.perf_counter_ns()
        bundle = self.bundles[profile]
        raw = pd.DataFrame([row]).drop(columns=TARGETS, errors="ignore")
        raw = raw.loc[:, bundle["pre"].feature_names_in_]
        x = bundle["pre"].transform(raw)
        attack = float(bundle["model"].predict_proba(x)[0, 1])
        novelty = float(anomaly_scores(bundle, raw)[0])
        baseline = bool(rule_baseline(raw).iloc[0])
        limits = bundle["modes"][mode]
        verdict = classification(attack, novelty, limits)
        return {
            "decision": verdict, "attack_score": attack, "anomaly_score": novelty,
            "rule_flag": baseline, "mode": mode, "thresholds": limits,
            "latency_ms": (time.perf_counter_ns() - started) / 1_000_000,
        }

    def explain(self, row, profile):
        bundle = self.bundles[profile]
        raw = pd.DataFrame([row]).loc[:, bundle["pre"].feature_names_in_]
        x = bundle["pre"].transform(raw)
        explainer = self.explainers[profile]
        contributions = explainer.shap_values(x)[0, :, 1]
        all_shap = aggregate_shap(bundle["pre"].get_feature_names_out(), contributions)
        ranked = sorted(all_shap, key=lambda key: abs(all_shap[key]), reverse=True)
        top = ranked[:6]
        for direction in (1, -1):
            supporting = next((key for key in ranked if all_shap[key] * direction > 0), None)
            if supporting and supporting not in top:
                top.append(supporting)
        comparisons = []
        for feature, bands in bundle["normal_bands"].items():
            value = float(raw.iloc[0][feature])
            lower, median, upper = bands
            if lower <= value <= upper:
                continue
            deviation = max(lower - value, value - upper)
            scale = max(upper - lower, abs(median) * 0.1, 1e-9)
            comparisons.append((deviation / scale, {
                "feature": feature, "label": FEATURES.get(feature, feature), "value": value,
                "p05": lower, "median": median, "p95": upper,
            }))
        return {
            "method": "TreeSHAP · supervised attack score",
            "base": float(explainer.expected_value[1]),
            "total": sum(all_shap.values()),
            "shap": [{"feature": key, "label": FEATURES.get(key, key),
                      "value": row[key], "effect": all_shap[key]} for key in top],
            "normal_comparison": [item for _, item in sorted(comparisons, key=lambda pair: pair[0], reverse=True)[:5]],
        }
