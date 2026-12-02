"""Exercise the running local release and capture evidence from actual inference."""
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx
from websockets.sync.client import connect

from src.sentinel import ROOT


def main(url="http://127.0.0.1:8000", output=None):
    url = url.rstrip("/")
    backup = ROOT / "defense" / "backup"
    backup.mkdir(exist_ok=True, parents=True)
    with httpx.Client(base_url=url, timeout=30) as client, connect(url.replace("http", "ws", 1) + "/api/stream") as ws:
        shell = client.get("/")
        shell.raise_for_status()
        assert "<title>SentinelAI" in shell.text
        ws.recv(timeout=5)
        summaries = {}
        for scenario in client.get("/api/scenarios").json():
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
            assert state["statistics"]["total"] == state["suspicious"]
            filtered = client.get("/api/incidents/page", params={"run": run, "limit": 3}).json()
            assert filtered["statistics"]["total"] == state["suspicious"]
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
                client.post(endpoint + "/notes", json={"text": "Release rehearsal: reviewed detector thresholds and local evidence."}).raise_for_status()
                client.patch(endpoint, json={"status": "Investigating"}).raise_for_status()
                if scenario == "known":
                    client.post(endpoint + "/quarantine", json={"confirmed": True}).raise_for_status()
                    release = client.request("DELETE", endpoint + "/quarantine", json={"confirmed": True})
                    release.raise_for_status()
                    assert not release.json()["quarantined"]
                client.patch(endpoint, json={"status": "Resolved"}).raise_for_status()
                retrieved = client.get(endpoint + "/report.pdf")
                retrieved.raise_for_status()
                assert retrieved.content.startswith(b"%PDF")
                (backup / f"{scenario}-incident.pdf").write_bytes(retrieved.content)
                csv = client.get("/api/incidents.csv", params={"q": f"SA-{incident['id']:05d}"})
                csv.raise_for_status()
                assert "severity" in csv.text and csv.text.count("\n") == 2
            if scenario.startswith("challenge-"):
                assert state["truth"] is None and state["comparison"] is None
                revealed = client.post("/api/reveal").json()
                assert revealed["truth"]["label"] == (0 if scenario == "challenge-normal" else 1)
                summaries[scenario]["revealed"] = revealed["truth"]
        client.post("/api/replay", json={"action": "reset"}).raise_for_status()
        evidence = {
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "scope": "Local production build, real HTTP and WebSocket. Includes configured eight-times pacing and event delivery. Excludes browser rendering.",
            "scenarios": summaries, "verified": ["production index", "WebSocket replay", "TreeSHAP consistency",
                                                   "held-out anomaly", "all status transitions", "analyst note", "simulated quarantine and release",
                                                   "filtered pagination and CSV", "PDF export", "all jury challenge reveals", "reset"],
        }
        target = Path(output) if output else ROOT / "reports" / "application-verification.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--url", default="http://127.0.0.1:8000", help="Running local console URL")
    cli.add_argument("--output", help="Application verification JSON; never overwrites saved research results by default")
    args = cli.parse_args()
    main(args.url, args.output)
