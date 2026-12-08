"""Triage, persistence, input boundaries and end-to-end analyst workflows."""
from concurrent.futures import ThreadPoolExecutor
import csv
from io import StringIO
import json
import sqlite3
import time

from fastapi.testclient import TestClient
import pytest

from app.main import allowed_origin, create_app
from app.store import Store, export_csv
from app.triage import severity
from src.sentinel import Engine, RELEASE


@pytest.fixture
def event():
    return {"run": "a" * 32, "at": "2026-12-02T10:00:00.000+00:00", "device": "library",
            "decision": "known", "risk": "High", "attack_score": .8, "anomaly_score": .7,
            "thresholds": {"attack": .8, "anomaly": .6, "review": .7}, "explanation": None,
            "raw_features": {"sttl": 62}, "challenge": False, "scenario": "Known benchmark attack"}


def test_triage_uses_threshold_evidence_not_ground_truth(event):
    assert severity(event)[0] == "Critical"
    event["anomaly_score"] = .59
    assert severity(event)[0] == "High"
    event.update(decision="anomaly", truth=0)
    assert severity(event)[0] == "Medium"
    event.update(decision="review", truth=1)
    assert severity(event)[0] == "Low"


def test_store_filters_exact_id_dates_and_statistics(tmp_path, event):
    store = Store(tmp_path / "history.sqlite3")
    ids = [store.record(event) for _ in range(12)]
    assert [r["id"] for r in store.list(query="SA-00001")] == [ids[0]]
    assert len(store.list(device="library", severity="Critical", run=event["run"])) == 12
    assert store.list(decision="review") == []
    assert store.list(start="2026-12-02T10:00:00.001+00:00") == []
    assert store.list(end=event["at"])
    assert store.list(query="' OR 1=1 --") == []
    assert store.list(query="SA-" + "9" * 70) == []
    assert len(store.list(query="benchmark")) == 12
    stats = store.statistics(run=event["run"])
    assert stats["severities"]["Critical"] == stats["active"] == 12
    assert stats["devices"]["library"]["severity"] == "Critical"
    assert "raw_features" not in store.get(ids[0])
    page = store.page(limit=3)
    assert len(page["items"]) == 3 and page["statistics"]["total"] == 12


@pytest.mark.parametrize(("device", "decision", "query"), [
    ("dns", "known", " DNS SERVICES "), ("library", "known", "Library Lab"),
    ("research", "known", "Research Lab"), ("admin", "known", "Admin Office"),
    ("library", "known", "lab"), ("dns", "known", "suspected attack"),
    ("dns", "review", "needs review"), ("dns", "anomaly", "anomaly"),
])
def test_history_search_matches_displayed_labels(tmp_path, event, device, decision, query):
    store = Store(tmp_path / "history.sqlite3")
    event.update(device=device, decision=decision)
    expected = store.record(event)
    store.record({**event, "device": "unrelated", "decision": "anomaly" if decision == "review" else "review",
                  "scenario": "Other replay"})
    filters = {"query": query, "device": device}
    page = store.page(**filters)
    assert [row["id"] for row in page["items"]] == [expected]
    assert page["statistics"]["total"] == 1
    exported = list(csv.DictReader(StringIO(export_csv(store.list(**filters)))))
    assert [row["id"] for row in exported] == [str(expected)]
    assert store.list(query=query, device="unrelated") == []


def test_concurrent_transitions_and_quarantine_audit(tmp_path, event):
    store = Store(tmp_path / "history.sqlite3")
    first, second = store.record(event), store.record(event)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: store.advance(first, "Acknowledged"), range(4)))
    assert sum(results) == 1
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: store.quarantine(first), range(4)))
    assert len(store.get(first)["timeline"]) == 3
    assert store.get(second)["timeline"][-1]["action"] == "Simulated quarantine applied"
    later = store.record(event)
    assert "scoring continues" in store.get(later)["timeline"][-1]["action"]
    store.quarantine(second, enabled=False)
    assert not store.get(first)["quarantined"]
    assert store.get(later)["timeline"][-1]["action"] == "Simulated quarantine released"
    restarted = Store(store.path)
    assert not restarted.quarantines(event["run"])


def test_challenge_filters_and_exports_do_not_leak_labels(tmp_path, event):
    event.update(challenge=True, family="Secret family", truth=1)
    store = Store(tmp_path / "history.sqlite3")
    store.record(event)
    assert store.list(query="Secret family") == []
    result = store.list()[0]
    assert "family" not in result and "truth" not in result
    assert "Secret family" not in export_csv([result])


def test_csv_neutralizes_spreadsheet_formulas():
    text = export_csv([{"scenario": " =HYPERLINK(\"bad\")", "device": "@SUM(1)", "attack_score": .8}])
    row = next(csv.DictReader(StringIO(text)))
    assert row["scenario"].startswith("'") and row["device"].startswith("'")
    assert row["attack_score"] == "0.8"


@pytest.mark.parametrize("origin", ["null", "http://[broken", "https://evil.example", "http://user@localhost", "http://localhost/path"])
def test_origin_rejects_malformed_and_foreign_sources(origin):
    assert not allowed_origin(origin, "localhost")


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with TestClient(create_app(tmp_path_factory.mktemp("workflows") / "history.sqlite3")) as connection:
        yield connection


def wait_finished(client):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        state = client.get("/api/state").json()
        assert state["status"] != "error", state
        if state["status"] == "finished":
            return state
        time.sleep(.03)
    pytest.fail("Replay did not finish within 30 seconds")


@pytest.mark.parametrize("body", [
    {"action": "start", "speed": "NaN"}, {"action": "start", "speed": "Infinity"},
    {"action": "start", "mode": "invented"}, {"action": "configure", "unknown": True},
    {"action": "start", "speed": 0}, {"action": "pause", "scenario": "known"},
    {"action": "configure", "speed": True}, {"action": "configure", "speed": "1"},
])
def test_command_boundaries(client, body):
    assert client.post("/api/replay", json=body).status_code == 422


@pytest.mark.parametrize("query", ["severity=Urgent", "device=unknown", "limit=151", "offset=-1",
    "start=2026-12-02T10:00:00", "start=2026-12-03T00:00:00Z&end=2026-12-02T00:00:00Z", "unknown=value"])
def test_filter_validation(client, query):
    assert client.get("/api/incidents?" + query).status_code == 422


def test_all_scenarios_and_offline_response_workflow(client):
    scenarios = client.get("/api/scenarios").json()
    for name in scenarios:
        response = client.post("/api/replay", json={"action": "start", "scenario": name, "speed": 8})
        assert response.status_code == 200
        state = wait_finished(client)
        assert state["flows"] == state["total"]
        assert state["statistics"]["total"] == state["suspicious"]
        if state["challenge"]:
            assert state["comparison"] is None and state["truth"] is None
            assert client.post("/api/reveal").json()["truth"] is not None
    client.post("/api/replay", json={"action": "start", "scenario": "known", "speed": 8})
    state = wait_finished(client)
    page = client.get("/api/incidents/page", params={"run": state["run"], "limit": 3}).json()
    assert len(page["items"]) == 3 and page["statistics"]["total"] > 3
    record = page["items"][0]
    endpoint = f"/api/incidents/{record['id']}"
    for confirmation in (False, 1, "true"):
        assert client.post(endpoint + "/quarantine", json={"confirmed": confirmation}).status_code == 422
    for text in (" ", "a", "\u0000bad", "a" * 1501):
        assert client.post(endpoint + "/notes", json={"text": text}).status_code == 422
    note = client.post(endpoint + "/notes", json={"text": " Compared both thresholds with independent logs. "}).json()
    assert note["timeline"][-1]["action"].endswith("logs.")
    assert client.post(endpoint + "/quarantine", json={"confirmed": True}).json()["quarantined"]
    assert not client.delete(endpoint + "/quarantine").status_code == 200
    released = client.request("DELETE", endpoint + "/quarantine", json={"confirmed": True}).json()
    assert not released["quarantined"]
    for status in ("Acknowledged", "Investigating", "Resolved"):
        assert client.patch(endpoint, json={"status": status}).json()["status"] == status
    assert client.get(endpoint + "/report.pdf").content.startswith(b"%PDF")
    assert client.get("/api/incidents.csv", params={"q": f"SA-{record['id']:05d}"}).text.count("\n") == 2
    assert client.get("/api/model-card").json()["calibration"]["deployed"] is False
    assert client.get("/api/incidents/999999").status_code == 404
    assert "not calibrated" in client.get("/api/model-card").json()["limitations"][0]


def test_headers_and_cross_site_protection(client):
    result = client.get("/api/state")
    assert result.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in result.headers["content-security-policy"]
    assert client.post("/api/replay", json={"action": "reset"}, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400


def test_storage_error_is_actionable(client, monkeypatch):
    def fail(**kwargs):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(client.app.state.store, "list", fail)
    result = client.get("/api/incidents")
    assert result.status_code == 503 and result.headers["retry-after"] == "2"
    assert "storage" in result.json()["detail"] and "locked" not in result.text


@pytest.mark.parametrize(("question", "expected"), [
    ("Why does the rule produce false alarms?", "TTL"),
    ("How is anomaly detection different?", "Isolation Forest"),
    ("Which device had the most activity?", "suspicious-flow count"),
    ("What happened recently?", "flows"),
    ("What steps should I take?", "independent logs"),
    ("Unsupported request", "Ask about recent traffic"),
])
def test_offline_assistant_topics(client, question, expected):
    result = client.post("/api/assistant", json={"question": question})
    assert result.status_code == 200 and expected in result.json()["answer"]
    assert result.json()["evidence"]


def test_stop_reset_and_websocket_origin(client):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/stream", headers={"origin": "https://foreign.example"}):
            pass
    client.post("/api/replay", json={"action": "start", "scenario": "mixed", "speed": .25})
    paused = client.post("/api/replay", json={"action": "pause"}).json()
    assert paused["status"] == "paused"
    stopped = client.post("/api/replay", json={"action": "stop"}).json()
    assert stopped["status"] == "stopped"
    assert client.get("/api/state").json()["flows"] == stopped["flows"]
    reset = client.post("/api/replay", json={"action": "reset"}).json()
    assert reset["flows"] == 0 and reset["mode"] == "balanced" and reset["speed"] == 1


def test_bundled_predictions_in_all_modes():
    engine = Engine()
    scenarios = json.loads((RELEASE / "replay.json").read_text())
    for name in ("normal", "known", "unfamiliar", "mixed"):
        row, profile = scenarios[name]["rows"][0], scenarios[name]["profile"]
        values = [engine.predict(row, mode, profile) for mode in ("maximum", "balanced", "low")]
        assert len({item["attack_score"] for item in values}) == 1
        assert len({item["anomaly_score"] for item in values}) == 1
        assert all(item["decision"] in {"normal", "known", "anomaly", "review"} for item in values)


def test_api_can_be_created_with_incomplete_frontend_build(tmp_path, monkeypatch):
    import app.main as main
    (tmp_path / "frontend" / "dist").mkdir(parents=True)
    monkeypatch.setattr(main, "ROOT", tmp_path)
    assert main.create_app() is not None
