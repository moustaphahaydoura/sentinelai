"""Both saved research protocols and the running detector remain independent."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app import research

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with TestClient(create_app(tmp_path_factory.mktemp("combined") / "history.sqlite3")) as api:
        yield api


def test_both_studies_match_their_own_saved_evidence_without_switching_the_engine(client):
    before = client.get("/api/state").json()
    experimental = client.get("/api/evaluation/experimental")
    pilot = client.get("/api/research")
    assert experimental.status_code == pilot.status_code == 200
    dev, study = experimental.json(), pilot.json()
    saved = json.loads((ROOT / "reports/robust-ids/pilot.json").read_bytes())
    selected = saved["scopes"]["closed"]["supervised_selection"]
    expected = saved["scopes"]["closed"]["supervised"][selected]["operating_points"]["recall_0.95"]["strict"]
    actual = next(row for row in study["models"] if row["name"] == selected)
    assert study["selected"] == selected
    assert actual["fpr"] == expected["fpr"] and actual["recall"] == expected["recall"]
    assert len(study["holdouts"]) == 9 and study["replay"] and study["reliability"]
    assert dev["scope"] == "Grouped development cross-validation"
    assert dev["independent_validation"] is False
    assert dev["experimental_historical_evaluation"] is False
    after = client.get("/api/state").json()
    assert before["engine"] == after["engine"] == "v1"
    assert before["thresholds"] == after["thresholds"]
    assert before["flows"] == after["flows"] == 0
    assert after["engines"]["experimental"]["available"]


def test_research_cache_does_not_reload_or_modify_a_replay(client, monkeypatch):
    original = client.get("/api/research").json()
    def unexpected():
        raise AssertionError("Successful immutable research read should be cached")
    monkeypatch.setattr(research, "load_research", unexpected)
    assert client.get("/api/research").json() == original
    client.post("/api/replay", json={"action": "configure", "engine": "experimental"})
    assert client.get("/api/research").json() == original
    assert client.get("/api/state").json()["engine"] == "experimental"
    client.post("/api/replay", json={"action": "reset"})


@pytest.mark.parametrize("failure", [None, ValueError("invalid evidence"), OSError("unreadable evidence")])
def test_missing_or_invalid_pilot_has_useful_error_and_leaves_v1_and_rf31_available(client, monkeypatch, failure):
    client.app.state.pilot_research = None
    def unavailable():
        if isinstance(failure, Exception):
            raise failure
        return failure
    monkeypatch.setattr(research, "load_research", unavailable)
    response = client.get("/api/research")
    assert response.status_code == 503 and "research evidence" in response.json()["detail"]
    assert client.get("/api/evaluation/experimental").status_code == 200
    assert client.get("/api/state").json()["engines"]["v1"]["available"]
    client.app.state.pilot_research = None
