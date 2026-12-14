"""Offline engine adapters. Never fit, recalibrate, or overwrite research artifacts."""
from hashlib import sha256
import json
import time

import joblib
import numpy as np
import pandas as pd
import shap

from research.final_runtime import predict as frozen_predict
from research.freeze import resolve_snapshot_path
from src.evaluate import rule_baseline
from src.sentinel import Engine, FEATURES, ROOT, aggregate_shap

STUDY = ROOT / "reports/final-selection-2026-12-07"
ARTIFACT = ROOT / "data/processed/final-selection-2026-12-07/final/runtime_bundle.joblib"
VERSION = "sentinel-rf31-experimental-2026-12-07"
FINGERPRINT = "d11769902208197c67c5faea5b0422f3575983395204708a749f5a6b7916ea19"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_experimental(root=ROOT):
    """Verify the pinned portable snapshot before deserializing the model."""
    study = root / "reports/final-selection-2026-12-07"
    snapshot = read(study / "runtime_freeze.json")
    fingerprint = sha256(json.dumps(snapshot["files_sha256"], sort_keys=True).encode()).hexdigest()
    if fingerprint != FINGERPRINT or snapshot["candidate_fingerprint"] != FINGERPRINT:
        raise ValueError("Experimental freeze fingerprint differs from the selected candidate")
    for original, expected in snapshot["files_sha256"].items():
        normalized = original.replace("\\", "/")
        marker = "/sentinelai-main/"
        if snapshot.get("path_format") == "repository-relative-v1":
            path = resolve_snapshot_path(snapshot, original, root)
            relative = normalized
        elif marker in normalized:
            relative = normalized.split(marker, 1)[1]
            path = (root / relative).resolve()
        else:
            raise ValueError("Unrecognized frozen artifact location")
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Frozen path escapes the repository")
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Experimental artifact checksum mismatch: " + relative)
    return snapshot


class ExperimentalEngine:
    def __init__(self):
        verify_experimental()
        self.bundle = joblib.load(ARTIFACT)
        if self.bundle.get("format") != "sentinel-experimental-runtime-v1":
            raise ValueError("Unsupported experimental inference format")
        self.config = self.bundle["metadata"]
        self.rf = self.bundle["rf"]
        if len(self.rf["columns"]) != 31 or self.config["architecture"] != "rf_feature_selected":
            raise ValueError("Unexpected experimental architecture")
        self.explainer = shap.TreeExplainer(self.rf["model"], feature_perturbation="tree_path_dependent")

    def limits(self, mode):
        return {"attack": self.bundle["policies"][mode]["attack"],
                "anomaly": self.bundle["queues"][mode]["service_if"],
                "review": self.bundle["queues"][mode]["rf_review"]}

    def predict(self, row, mode, review=False, service_investigation=False):
        started = time.perf_counter_ns()
        frame = pd.DataFrame([row])
        result = frozen_predict(self.bundle, frame, mode, review, service_investigation)
        immediate, reviewed, anomaly = (bool(result[key][0]) for key in ("alert", "review", "anomaly_investigation"))
        kind = "known" if immediate else "review" if reviewed else "anomaly" if anomaly else "normal"
        rank = result["normal_reference_rank"]
        context = None
        if service_investigation:
            service = str(row["service"])
            local = service in self.bundle["service_reference"]["local"]
            reference = self.bundle["service_reference"]["local"].get(service, self.bundle["service_reference"]["global"])
            context = {"service": service, "reference": "service-specific" if local else "global fallback",
                       "normal_reference_rows": len(reference)}
        return {"decision": kind, "attack_score": float(result["attack_score"][0]),
                "anomaly_score": float(rank[0]) if rank is not None else None,
                "anomaly_score_kind": "normal_reference_rank" if rank is not None else "not_computed",
                "anomaly_context": context, "rule_flag": bool(rule_baseline(frame).iloc[0]),
                "mode": mode, "thresholds": self.limits(mode), "engine": "experimental", "version": VERSION,
                "experimental": True, "model_profile": "frozen-31", "immediate_alert": immediate,
                "queue": "immediate_attack" if immediate else "score_review" if reviewed else "anomaly_investigation" if anomaly else "none",
                "review_enabled": review, "service_investigation_enabled": service_investigation,
                "artifact_sha256": "295bb0f359967cae14cc87ed785a2e2230cb2966a920345372181ff0f830e5c8",
                "latency_ms": (time.perf_counter_ns()-started)/1_000_000}

    def explain(self, row):
        frame = pd.DataFrame([row]).loc[:, self.rf["columns"]]
        x = self.rf["pre"].transform(frame)
        values = self.explainer.shap_values(x)[0, :, 1]
        grouped = aggregate_shap(self.rf["pre"].get_feature_names_out(), values)
        ranked = sorted(grouped, key=lambda key: abs(grouped[key]), reverse=True)
        selected = ranked[:6]
        for direction in (1, -1):
            key = next((key for key in ranked if grouped[key]*direction > 0), None)
            if key and key not in selected:
                selected.append(key)
        base, total = float(self.explainer.expected_value[1]), sum(grouped.values())
        score = float(self.rf["model"].predict_proba(x)[0, 1])
        if not np.isclose(base+total, score, atol=1e-6):
            raise ValueError("Experimental TreeSHAP additivity check failed")
        return {"method": "TreeSHAP · frozen experimental 31-feature RF", "version": VERSION,
                "engine": "experimental", "feature_count": 31, "base": base, "total": total,
                "shap": [{"feature": key, "label": FEATURES.get(key, key), "value": row[key], "effect": grouped[key]} for key in selected],
                "normal_comparison": [],
                "normal_reference_note": "The frozen experimental artifact contains no normal percentile bands. V1 reference bands are not reused."}


class DetectionEngines:
    def __init__(self, v1=None):
        self.v1 = v1 or Engine()
        self.experimental = None
        self.experimental_error = None
        try:
            self.experimental = ExperimentalEngine()
        except (OSError, ValueError, KeyError, ImportError) as error:
            self.experimental_error = "Frozen experimental files are missing or failed integrity checks. V1 remains available."
            import logging
            logging.getLogger(__name__).warning("Experimental engine unavailable: %s", error)

    def catalog(self):
        return {"v1": {"name": "Original V1", "version": self.v1.manifest["version"], "available": True, "experimental": False},
                "experimental": {"name": "Optimized RF31", "version": VERSION, "available": self.experimental is not None,
                                 "experimental": True, "error": self.experimental_error, "fingerprint": FINGERPRINT}}

    def limits(self, engine, mode, profile):
        return self.experimental.limits(mode) if engine == "experimental" else self.v1.bundles[profile]["modes"][mode]

    def score(self, row, mode, profile, selected="v1", review=False, service_investigation=False):
        original = self.v1.predict(row, mode, profile)
        original.update(engine="v1", version=self.v1.manifest["version"], experimental=False, model_profile=profile,
                        immediate_alert=original["decision"] in {"known", "anomaly"}, anomaly_score_kind="raw_IF_novelty",
                        queue="immediate_attack" if original["decision"] in {"known", "anomaly"} else "score_review" if original["decision"] == "review" else "none")
        pair = {"v1": original}
        if self.experimental is not None:
            pair["experimental"] = self.experimental.predict(row, mode, review, service_investigation)
        if selected not in pair:
            raise ValueError(self.experimental_error)
        return {**pair[selected], "engine_decisions": {key: {k: r[k] for k in ("decision", "immediate_alert", "attack_score")} for key, r in pair.items()}}

    def explain(self, row, engine, profile, version):
        if engine == "experimental":
            if self.experimental is None or version != VERSION:
                return None
            return self.experimental.explain(row)
        if version != self.v1.manifest["version"]:
            return None
        return {**self.v1.explain(row, profile), "engine": "v1", "version": version}


def research_evidence():
    """Serve saved development results; never evaluate or tune on HTTP requests."""
    verify_experimental()
    path = STUDY / "development.json"
    expected = read(STUDY / "selection_evidence.json")["development_sha256"]
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Saved development evidence checksum mismatch")
    data = read(path)
    canonical = data["seeds"]["42"]
    mapping = {"v1": "v1_hybrid", "experimental": "rf_feature_selected", "retuned_rf": "rf_retuned"}
    metrics = {key: {mode: canonical["metrics"][name][mode] for mode in ("low", "balanced", "maximum")} for key, name in mapping.items()}
    budgets = {key: [{"operation": op, **metric} for op, metric in canonical["metrics"][name].items()
                     if op.startswith("budget_") or op in {"low", "balanced", "maximum"}] for key, name in mapping.items()}
    for rows in budgets.values():
        rows.sort(key=lambda row: (row["fpr"], row["recall"], row["operation"]))
    seeds = {str(seed): {key: data["seeds"][str(seed)]["metrics"][name]["low"] for key, name in mapping.items()} for seed in (42, 1729, 2026)}
    config = read(STUDY / "final_config.json")
    return {"scope": "Grouped development cross-validation", "n": 107740, "canonical_seed": 42,
            "seeds": seeds, "metrics": metrics, "budget_points": budgets,
            "confidence_intervals": data["paired_seed_group_delta_95"]["rf_feature_selected"],
            "matched": {key: canonical["matched"][name] for key, name in mapping.items()},
            "features": config["alert_features"], "excluded_features": config["excluded_timing_features"],
            "parameters": config["alert_parameters"], "thresholds": read(STUDY / "frozen_thresholds.json"),
            "queues": [q for q in canonical["queues"] if q["detector"] == "rf_feature_selected" and q["mode"] == "low" and q["operation"] == "normal_0.005"],
            "fingerprint": FINGERPRINT, "version": VERSION, "independent_validation": False,
            "experimental_historical_evaluation": False,
            "disclosures": ["Development model procedures were refitted inside grouped folds; these are not direct evaluations of the final fitted artifact or deployed V1 weights.",
                "All modes and budget points were selected on calibration groups. This explorer cannot change deployed thresholds.",
                "Seeds vary estimators on the same partitions. Confidence intervals condition on saved predictions, not independent sites.",
                "No compatible independent validation data was evaluated. No live-network protection is provided.",
                "The experimental engine was trained with all families. V1 family-excluded demonstrations do not establish experimental unseen-family detection."]}
