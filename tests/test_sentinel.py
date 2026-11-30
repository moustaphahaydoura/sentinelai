import json
import time

from fastapi.testclient import TestClient
import numpy as np
import pytest

from app.main import create_app
from src.sentinel import RELEASE, RESULTS, Engine, classification


@pytest.fixture(scope="module")
def demo_db(tmp_path_factory):
    return tmp_path_factory.mktemp("sentinel") / "history.sqlite3"


def wait_state(client, condition, timeout=12):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = client.get("/api/state").json()
        assert state["status"] != "error", state["error"]
        if condition(state):
            return state
        time.sleep(.05)
    pytest.fail(f"Replay condition not reached. Last state: {state}")


def test_decision_order_and_boundaries():
    limits = {"attack": .8, "anomaly": .6, "review": .7}
    assert classification(.8, .7, limits) == "known"
    assert classification(.79, .6, limits) == "anomaly"
    assert classification(.7, .59, limits) == "review"
    assert classification(.69, .59, limits) == "normal"


def test_saved_research_evidence_and_explanations():
    results = json.loads((RESULTS / "evaluation.json").read_text(encoding="utf-8"))
    assert results["data"]["grouped_validation_overlap"] == 0
    assert results["data"]["strict_test"] + results["original"]["legacy_partition"]["test_overlap_with_official_train"] == 82332
    assert results["original"]["test"]["rule"]["fp"] == 19178
    assert results["original"]["test"]["forest"]["fp"] == 9929
    for scope in ("official", "strict", "validation"):
        for detectors in results[scope]["modes"].values():
            assert detectors["hybrid"]["tp"] >= max(detectors["anomaly"]["tp"], detectors["supervised"]["tp"])
            assert detectors["hybrid"]["fp"] >= max(detectors["anomaly"]["fp"], detectors["supervised"]["fp"])
    for family in results["held_out"]:
        assert family["hybrid"]["tp"] - family["supervised"]["tp"] == family["rescued"]
        assert family["hybrid"]["fp"] - family["supervised"]["fp"] == family["extra_false_alarms"]
    engine = Engine()
    scenarios = json.loads((RELEASE / "replay.json").read_text(encoding="utf-8"))
    for name, profile in (("known", "full"), ("unfamiliar", "heldout")):
        row = scenarios[name]["rows"][0]
        result = engine.predict(row, "balanced", profile)
        evidence = engine.explain(row, profile)
        assert np.isclose(evidence["base"] + evidence["total"], result["attack_score"], atol=1e-6)
        assert result["latency_ms"] > 0


def test_replay_controls_incident_response_and_persistence(demo_db):
    with TestClient(create_app(demo_db)) as client:
        assert client.get("/api/state").json()["status"] == "idle"
        assert client.post("/api/replay", json={"action": "start", "scenario": "invalid"}).status_code == 422
        assert client.post("/api/replay", json={"action": "start"}, headers={"origin": "https://example.org"}).status_code == 403
        with client.websocket_connect("/api/stream") as ws:
            assert ws.receive_json()["flows"] == 0
            assert client.post("/api/replay", json={"action": "start", "scenario": "known", "speed": 8}).status_code == 200
            assert ws.receive_json()["status"] in {"running", "finished"}
        wait_state(client, lambda state: state["flows"] >= 1)
        assert client.post("/api/replay", json={"action": "pause"}).json()["status"] in {"paused", "finished"}
        client.post("/api/replay", json={"action": "resume"})
        state = wait_state(client, lambda state: state["status"] == "finished")
        assert state["flows"] == state["total"] and state["active_incidents"] > 0
        first = client.get("/api/incidents").json()[0]
        pid = "/api/incidents/" + str(first["id"])
        assert client.patch(pid, json={"status": "Resolved"}).status_code == 409
        assert client.patch(pid, json={"status": "Acknowledged"}).json()["status"] == "Acknowledged"
        assert client.post(pid + "/quarantine", json={"confirmed": False}).status_code == 422
        assert client.post(pid + "/quarantine", json={"confirmed": True}).json()["quarantined"]
        assert client.post(pid + "/quarantine", json={"confirmed": True}).json()["quarantined"]
        assert client.patch(pid, json={"status": "Investigating"}).status_code == 200
        final = client.patch(pid, json={"status": "Resolved"}).json()
        assert len(final["timeline"]) == 5
        assert client.get(pid + "/report.pdf").content.startswith(b"%PDF")
        assert "attack_score" in client.get("/api/incidents.csv?status=Resolved").text
        assert client.get("/api/incidents?status=Resolved").json()[0]["id"] == first["id"]
        assert "score" in client.post("/api/assistant", json={"question": "Why was this flagged?", "incident": first["id"]}).json()["answer"]
        assert client.post("/api/replay", json={"action": "reset"}).json()["flows"] == 0
        assert client.get(pid).json()["status"] == "Resolved"
    with TestClient(create_app(demo_db)) as restarted:
        assert restarted.get(pid).json()["quarantined"]
        assert restarted.get("/api/state").json()["flows"] == 0


def test_challenge_reveal(demo_db):
    with TestClient(create_app(demo_db)) as client:
        assert client.post("/api/reveal").status_code == 409
        client.post("/api/replay", json={"action": "start", "scenario": "challenge-unfamiliar", "speed": 8})
        state = wait_state(client, lambda state: state["status"] == "finished")
        assert state["challenge"] and state["truth"] is None and state["comparison"] is None
        revealed = client.post("/api/reveal").json()
        assert revealed["truth"]["label"] == 1
        assert revealed["comparison"]
