"""Exercise the running local release and capture evidence from actual inference."""
from datetime import datetime, timezone
import json
from time import perf_counter

import httpx
from websockets.sync.client import connect

from src.sentinel import ROOT, RESULTS


def main():
    url = "http://127.0.0.1:8000"
    backup = ROOT / "defense" / "backup"
    backup.mkdir(exist_ok=True, parents=True)
    with httpx.Client(base_url=url, timeout=15) as client, connect("ws://127.0.0.1:8000/api/stream") as ws:
        shell = client.get("/")
        shell.raise_for_status()
        assert "<title>SentinelAI" in shell.text
        ws.recv(timeout=5)
        summaries = {}
        for scenario in ("normal", "known", "unfamiliar", "mixed", "challenge-unfamiliar"):
            start = perf_counter()
            response = client.post("/api/replay", json={"action": "start", "scenario": scenario, "speed": 8})
            response.raise_for_status()
            run = response.json()["run"]
            first = None
            while True:
                state = json.loads(ws.recv(timeout=20))
                if state["run"] != run:
                    continue
                if state["flows"] and first is None:
                    first = perf_counter() - start
                assert state["status"] != "error", state
                if state["status"] == "finished":
                    break
            duration = perf_counter() - start
            summaries[scenario] = {
                "completed_flows": state["flows"], "first_stream_update_ms": round(first * 1000, 2),
                "elapsed_ms": round(duration * 1000, 2), "replay_flows_per_second": round(state["flows"] / duration, 2),
                "suspicious": state["suspicious"], "anomalies": state["anomalies"],
                "comparison": state["comparison"],
            }
            assert state["flows"] == state["total"]
            if scenario in {"known", "unfamiliar"}:
                incident = state["recent"][0]
                endpoint = f"/api/incidents/{incident['id']}"
                detail = client.get(endpoint)
                detail.raise_for_status()
                record = detail.json()
                assert abs(record["explanation"]["base"] + record["explanation"]["total"] - record["attack_score"]) < 1e-6
                if scenario == "unfamiliar":
                    assert record["decision"] == "anomaly"
                client.patch(endpoint, json={"status": "Acknowledged"}).raise_for_status()
                if scenario == "known":
                    client.post(endpoint + "/quarantine", json={"confirmed": True}).raise_for_status()
                retrieved = client.get(endpoint + "/report.pdf")
                retrieved.raise_for_status()
                assert retrieved.content.startswith(b"%PDF")
                (backup / f"{scenario}-incident.pdf").write_bytes(retrieved.content)
            if scenario == "challenge-unfamiliar":
                assert state["truth"] is None and state["comparison"] is None
                revealed = client.post("/api/reveal").json()
                assert revealed["truth"]["label"] == 1
                summaries[scenario]["revealed"] = revealed["truth"]
        client.post("/api/replay", json={"action": "reset"}).raise_for_status()
        evidence = {
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "scope": "Local production build, real HTTP and WebSocket. Includes configured eight-times pacing and event delivery. Excludes browser rendering.",
            "scenarios": summaries, "verified": ["production index", "WebSocket replay", "TreeSHAP consistency",
                                                   "held-out anomaly", "incident transition", "simulated quarantine",
                                                   "PDF export", "jury challenge reveal", "reset"],
        }
        (RESULTS / "release_check.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
