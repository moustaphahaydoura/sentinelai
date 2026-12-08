"""Repeatable offline startup and preservation audit. Does not train or retune."""
from pathlib import Path
from hashlib import sha256
import csv
import json
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
attempts = []
original_connect = socket.socket.connect
original_connect_ex = socket.socket.connect_ex
original_lookup = socket.getaddrinfo


def local(address):
    return isinstance(address, tuple) and str(address[0]).lower() in {"127.0.0.1", "::1", "localhost"}


def guarded_connect(self, address):
    if self.family != getattr(socket, "AF_UNIX", None) and not local(address):
        attempts.append(str(address))
        raise AssertionError("Outbound network access during offline verification")
    return original_connect(self, address)


def guarded_connect_ex(self, address):
    if self.family != getattr(socket, "AF_UNIX", None) and not local(address):
        attempts.append(str(address))
        raise AssertionError("Outbound network access during offline verification")
    return original_connect_ex(self, address)


def guarded_lookup(host, *args, **kwargs):
    if host not in {None, "127.0.0.1", "::1", "localhost", b"localhost"}:
        attempts.append(str(host))
        raise AssertionError("External DNS lookup during offline verification")
    return original_lookup(host, *args, **kwargs)


socket.socket.connect = guarded_connect
socket.socket.connect_ex = guarded_connect_ex
socket.getaddrinfo = guarded_lookup

# Guard before cold application/model imports. No research environment is needed.
from fastapi.testclient import TestClient
from app.main import create_app
from app.detection import verify_experimental, ARTIFACT

snapshot = verify_experimental()
runtime = ROOT / "runtime"
runtime.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix="offline-check-", dir=runtime) as temporary:
    assert Path(temporary).resolve().is_relative_to(runtime.resolve())
    with TestClient(create_app(Path(temporary) / "history.sqlite3")) as client:
        initial = client.get("/api/state").json()
        assert initial["engine"] == "v1" and initial["mode"] == "balanced"
        assert initial["engines"]["experimental"]["available"]
        assert not initial["review_enabled"] and not initial["service_investigation_enabled"]
        assert client.get("/").status_code == 200
        evidence = client.get("/api/evaluation/experimental").json()
        assert not evidence["independent_validation"] and not evidence["experimental_historical_evaluation"]
        response = client.post("/api/replay", json={"action":"configure", "engine":"experimental", "review":True, "service_investigation":True})
        assert response.status_code == 200 and response.json()["thresholds"]["attack"] == .74225
        client.post("/api/replay", json={"action":"start", "scenario":"experimental-queues", "speed":8})
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            state = client.get("/api/state").json()
            assert state["status"] != "error", state
            if state["status"] == "finished":
                break
            time.sleep(.1)
        assert state["status"] == "finished", state
        assert (state["flows"], state["immediate_alerts"], state["review_cases"], state["anomalies"]) == (6,2,2,2)
        records = client.get("/api/incidents").json()
        for record in records:
            endpoint = f"/api/incidents/{record['id']}"
            incident = client.get(endpoint).json()
            assert incident["explanation"]["engine"] == "experimental"
            assert abs(incident["explanation"]["base"]+incident["explanation"]["total"]-incident["attack_score"]) < 1e-6
            assert client.get(endpoint+"/report.pdf").content.startswith(b"%PDF")
        assert client.post("/api/assistant", json={"question":"Explain the prediction", "incident":records[0]["id"]}).status_code == 200
        assert client.get("/api/incidents.csv").status_code == 200
        reset = client.post("/api/replay", json={"action":"reset"}).json()
        assert reset["engine"] == "v1" and reset["flows"] == 0
        assert len(client.get("/api/incidents").json()) == 6

assert not attempts
assert "xgboost" not in sys.modules and "research.opt_training" not in sys.modules
protected = json.loads((OUT / "preserved_research.json").read_text(encoding="utf-8"))
changed = [name for name, expected in protected.items() if not (ROOT/name).is_file() or sha256((ROOT/name).read_bytes()).hexdigest() != expected]
assert not changed, changed
unchanged = ["launch.ps1", "requirements-runtime.txt", "requirements-lock.txt", "requirements.txt", "frontend/package.json", "frontend/package-lock.json", "src/sentinel.py", "src/preprocess.py"]
assert subprocess.run(["git", "diff", "--quiet", "--", *unchanged], cwd=ROOT).returncode == 0
assert subprocess.check_output(["git", "check-ignore", str(ARTIFACT)], cwd=ROOT).decode().strip()

with (OUT / "filtered-experimental-history.csv").open(encoding="utf-8-sig", newline="") as handle:
    exported = list(csv.DictReader(handle))
assert len(exported) == 1 and exported[0]["id"] == "6" and exported[0]["engine"] == "experimental"
assert (OUT / "experimental-incident.pdf").read_bytes().startswith(b"%PDF")
suites = ET.parse(OUT / "backend-tests.xml").getroot().findall("testsuite")
tests = {key:sum(int(s.attrib.get(key,0)) for s in suites) for key in ("tests", "failures", "errors", "skipped")}
assert tests["tests"] == 117 and tests["failures"] + tests["errors"] == 0
result = {"scope":"Cold application/model startup and offline workflow with external DNS/connections blocked in-process; not an OS firewall or physical disconnection test",
          "default_engine":"v1", "experimental_available":True, "disabled_queues_on_startup":True,
          "offline_queue_walkthrough":{"flows":6,"immediate_alerts":2,"review_cases":2,"anomaly_cases":2},
          "offline_shap_pdf_csv_assistant_and_reset":True, "external_network_attempts":attempts,
          "xgboost_loaded":False, "research_training_loaded":False,
          "protected_research_files_checked":len(protected), "protected_files_changed":changed,
          "unchanged_launch_dependencies_v1_source":unchanged, "large_artifact_git_ignored":True,
          "runtime_fingerprint":snapshot["candidate_fingerprint"], "artifact_sha256":sha256(ARTIFACT.read_bytes()).hexdigest(),
          "browser_download_files_verified":True, "backend_regression":tests}
(OUT / "offline-verification.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
print(json.dumps(result, indent=2))
