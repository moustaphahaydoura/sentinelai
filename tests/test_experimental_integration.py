"""Frozen offline integration: parity, provenance, queues and V1 rollback."""
import json
import time
from hashlib import sha256

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import detection
from app.main import create_app
from app.triage import severity
from src.sentinel import RELEASE, ROOT


@pytest.fixture(scope="module")
def registry():
    return detection.DetectionEngines()


@pytest.fixture(scope="module")
def examples():
    return json.loads((ROOT / "app/experimental_replay.json").read_text())["rows"]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with TestClient(create_app(tmp_path_factory.mktemp("experimental") / "history.sqlite3")) as client:
        yield client


def finish(client):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        state = client.get("/api/state").json()
        assert state["status"] != "error", state
        if state["status"] == "finished":
            return state
        time.sleep(.1)
    pytest.fail(f"Experimental replay did not complete: {state}")


@pytest.mark.parametrize("mode", ["low", "balanced", "maximum"])
@pytest.mark.parametrize(("review", "service"), [(False, False), (True, False), (False, True), (True, True)])
def test_exact_research_inference_parity(registry, examples, mode, review, service):
    # Independently deserialize the original research wrapper; it is never refit.
    artifact = ROOT / "data/processed/final-selection-2026-12-07/final/experimental_detector.joblib"
    before = sha256(artifact.read_bytes()).hexdigest()
    research = joblib.load(artifact)
    scenarios = json.loads((RELEASE / "replay.json").read_text())
    rows = examples + [case["rows"][0] for case in scenarios.values()]
    expected = research.predict(pd.DataFrame(rows), mode, review, service)
    actual = [registry.experimental.predict(row, mode, review, service) for row in rows]
    assert np.allclose([r["attack_score"] for r in actual], expected["attack_score"], rtol=0, atol=1e-12)
    for channel, key in (("alert", "known"), ("review", "review"), ("anomaly_investigation", "anomaly")):
        assert np.array_equal([r["decision"] == key for r in actual], expected[channel])
    assert all(r["thresholds"]["attack"] == research.policies[mode]["attack"] for r in actual)
    if service:
        assert np.allclose([r["anomaly_score"] for r in actual], expected["normal_reference_rank"], rtol=0, atol=1e-12)
    else:
        assert all(r["anomaly_score"] is None for r in actual)
    assert sha256(artifact.read_bytes()).hexdigest() == before


def test_experimental_shap_matches_its_own_model_and_features(registry, examples):
    for row in examples:
        explanation = registry.experimental.explain(row)
        prediction = registry.experimental.predict(row, "low")
        assert abs(explanation["base"] + explanation["total"] - prediction["attack_score"]) < 1e-6
        assert all(item["feature"] in registry.experimental.rf["columns"] for item in explanation["shap"])
        assert explanation["version"] == detection.VERSION
        assert explanation["normal_comparison"] == []  # Never attach V1 bands to the experimental model.


def test_integrity_failure_leaves_v1_available(registry, monkeypatch):
    def broken():
        raise ValueError("Simulated missing/tampered artifact")
    monkeypatch.setattr(detection, "ExperimentalEngine", broken)
    engines = detection.DetectionEngines(v1=registry.v1)
    assert engines.catalog()["v1"]["available"]
    assert not engines.catalog()["experimental"]["available"]
    row = json.loads((RELEASE / "replay.json").read_text())["known"]["rows"][0]
    assert engines.score(row, "balanced", "full")["attack_score"] == registry.v1.predict(row, "balanced", "full")["attack_score"]


def test_freeze_fingerprint_is_pinned(monkeypatch):
    monkeypatch.setattr(detection, "FINGERPRINT", "0" * 64)
    with pytest.raises(ValueError, match="fingerprint"):
        detection.verify_experimental()


@pytest.mark.parametrize("payload", [{"engine":"unknown"}, {"review":"true"}, {"service_investigation":1}, {"attack_threshold":.1}])
def test_experimental_command_validation(client, payload):
    assert client.post("/api/replay", json={"action":"configure", **payload}).status_code == 422


def test_queue_routes_same_flow_comparison_and_historical_explanations(client, registry, examples):
    client.post("/api/replay", json={"action":"reset"})
    original = client.get("/api/state").json()
    assert original["engine"] == "v1" and original["mode"] == "balanced"
    assert not original["review_enabled"] and not original["service_investigation_enabled"]
    configured = client.post("/api/replay", json={"action":"configure", "engine":"experimental", "review":True, "service_investigation":True}).json()
    assert configured["mode"] == "low" and configured["thresholds"]["attack"] == .74225
    assert client.post("/api/replay", json={"action":"start", "scenario":"experimental-queues", "speed":8}).status_code == 200
    state = finish(client)
    assert state["flows"] == 6
    assert (state["immediate_alerts"], state["review_cases"], state["anomalies"]) == (2, 2, 2)
    for engine in ("v1", "experimental"):
        expected = {k:0 for k in ("tp", "fp", "fn", "tn")}
        for row in examples:
            p = registry.score(row, "low", "full", "experimental", True, True)["engine_decisions"][engine]
            bucket = ("tp" if row["label"] else "fp") if p["immediate_alert"] else ("fn" if row["label"] else "tn")
            expected[bucket] += 1
        assert {k:state["engine_comparison"][engine].get(k,0) for k in expected} == expected
        assert state["engine_comparison"][engine]["flows"] == 6
    records = client.get("/api/incidents", params={"run":state["run"]}).json()
    assert {r["decision"] for r in records} == {"known", "anomaly", "review"}
    assert {r["severity"] for r in records} == {"High", "Medium", "Low"}
    for term, decision in (("Immediate attack alert", "known"), ("RF score review", "review"), ("Anomaly investigation", "anomaly")):
        found = client.get("/api/incidents", params={"q":term, "run":state["run"]}).json()
        assert len(found) == 2 and all(row["decision"] == decision for row in found)
    # Change the active engine before first opening incidents: stored provenance must win.
    rollback = client.post("/api/replay", json={"action":"configure", "engine":"v1"}).json()
    assert rollback["engine"] == "v1" and rollback["flows"] == 0 and rollback["run"] != state["run"]
    for record in records:
        endpoint = "/api/incidents/" + str(record["id"])
        evidence = client.get(endpoint).json()
        assert evidence["explanation"]["engine"] == "experimental"
        assert abs(evidence["explanation"]["base"]+evidence["explanation"]["total"]-evidence["attack_score"]) < 1e-6
        assert client.get(endpoint + "/report.pdf").content.startswith(b"%PDF")
        answer = client.post("/api/assistant", json={"question":"Explain the prediction", "incident":record["id"]}).json()
        assert detection.VERSION in answer["answer"]
        if record["decision"] == "anomaly":
            assert "not an immediate attack alert" in evidence["summary"]
    exported = client.get("/api/incidents.csv", params={"run":state["run"]}).text
    assert detection.VERSION in exported and "anomaly_investigation" in exported
    client.post("/api/replay", json={"action":"reset"})
    assert client.get("/api/state").json()["engine"] == "v1"


def test_running_configuration_changes_are_atomic(client):
    client.post("/api/replay", json={"action":"reset"})
    client.post("/api/replay", json={"action":"start", "scenario":"mixed", "speed":.25})
    before = client.get("/api/state").json()
    response = client.post("/api/replay", json={"action":"configure", "engine":"experimental", "mode":"low"})
    assert response.status_code == 409
    after = client.get("/api/state").json()
    assert after["engine"] == before["engine"] == "v1" and after["mode"] == before["mode"]
    assert client.post("/api/replay", json={"action":"configure", "speed":8}).status_code == 200
    client.post("/api/replay", json={"action":"stop"})


def test_development_evidence_is_exact_and_separate_from_historical(client):
    response = client.get("/api/evaluation/experimental")
    assert response.status_code == 200
    e = response.json()
    assert not e["independent_validation"] and not e["experimental_historical_evaluation"]
    assert e["metrics"]["experimental"]["low"]["fp"] == 1224
    assert e["metrics"]["experimental"]["low"]["fn"] == 8191
    assert e["metrics"]["v1"]["low"]["fp"] == 1405
    assert len(e["features"]) == 31
    historical = client.get("/api/evaluation").json()
    assert historical["version"] == "sentinel-v1"
    assert historical["original"]["test"]["forest"]["fp"] == 9929


def test_experimental_anomaly_does_not_promote_rf_alert_priority():
    event = {"experimental":True, "decision":"known", "attack_score":1., "anomaly_score":1., "thresholds":{"anomaly":.99}}
    assert severity(event)[0] == "High"
