"""Verify the packaged submission without fitting, tuning, or downloading data."""
import argparse
from hashlib import sha256
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def verify_files():
    spec = json.loads((ROOT / "submission/runtime-manifest.json").read_text(encoding="utf-8"))
    for relative, expected in spec["files_sha256"].items():
        path = (ROOT / relative).resolve()
        if not path.is_relative_to(ROOT.resolve()):
            raise ValueError("Manifest path escapes the checkout")
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Packaged file differs: " + relative)
    return spec


def verify_runtime(research_parity=False):
    if sys.version_info[:2] != (3, 12):
        raise ValueError("Use the documented Python 3.12 environment")
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".mpl-cache"))
    from fastapi.testclient import TestClient
    import numpy as np
    import pandas as pd
    from app.main import create_app
    from app.detection import ARTIFACT, FINGERPRINT, verify_experimental

    freeze = verify_experimental()
    assert freeze["candidate_fingerprint"] == FINGERPRINT
    rows = json.loads((ROOT / "app/experimental_replay.json").read_text(encoding="utf-8"))["rows"]
    runtime = ROOT / "runtime"
    runtime.mkdir(exist_ok=True)
    comparisons = []
    parent = None
    if research_parity:
        import joblib
        parent = joblib.load(ARTIFACT.with_name("experimental_detector.joblib"))
    with tempfile.TemporaryDirectory(prefix="submission-check-", dir=runtime) as temporary:
        assert Path(temporary).resolve().is_relative_to(runtime.resolve())
        with TestClient(create_app(Path(temporary) / "history.sqlite3")) as client:
            state = client.get("/api/state").json()
            assert state["engine"] == "v1" and state["mode"] == "balanced"
            assert not state["review_enabled"] and not state["service_investigation_enabled"]
            assert state["engines"]["experimental"]["available"]
            assert client.get("/").status_code == 200
            for name in ["v1", "experimental"]:
                assert client.post("/api/replay", json={"action":"configure", "engine":name}).status_code == 200
            engines = client.app.state.replay.engines
            for mode in ("low", "balanced", "maximum"):
                original = [engines.v1.predict(row, mode, "full") for row in rows]
                assert all(np.isfinite(r["attack_score"]) for r in original)
                for review, service in ((False,False), (True,False), (False,True), (True,True)):
                    actual = [engines.experimental.predict(row, mode, review, service) for row in rows]
                    for r in actual:
                        assert r["immediate_alert"] == (r["attack_score"] >= r["thresholds"]["attack"])
                        assert (r["anomaly_score"] is not None) == service
                    if parent is not None:
                        expected = parent.predict(pd.DataFrame(rows), mode, review, service)
                        assert np.allclose([r["attack_score"] for r in actual], expected["attack_score"], rtol=0, atol=1e-12)
                        for field, label in (("alert","known"),("review","review"),("anomaly_investigation","anomaly")):
                            assert np.array_equal([r["decision"]==label for r in actual], expected[field])
                        if service:
                            assert np.allclose([r["anomaly_score"] for r in actual], expected["normal_reference_rank"], rtol=0, atol=1e-12)
                    comparisons.append({"mode":mode,"review":review,"service_investigation":service,"rows":len(rows)})
            for row in rows:
                predicted = engines.experimental.predict(row,"low")
                explanation = engines.experimental.explain(row)
                assert abs(explanation["base"]+explanation["total"]-predicted["attack_score"]) < 1e-6
            evidence = client.get("/api/evaluation/experimental")
            assert evidence.status_code == 200
            assert evidence.json()["independent_validation"] is False
            pilot_response = client.get("/api/research")
            assert pilot_response.status_code == 200
            pilot = pilot_response.json()
            assert pilot["models"] and pilot["replay"] and len(pilot["holdouts"]) == 9
            assert client.get("/api/state").json()["engine"] == "experimental"
            configured = client.post("/api/replay",json={"action":"configure","engine":"experimental","mode":"low","review":True,"service_investigation":True})
            assert configured.json()["thresholds"]["attack"] == .74225
            client.post("/api/replay",json={"action":"start","scenario":"experimental-queues","speed":8})
            deadline = time.monotonic()+30
            while time.monotonic()<deadline:
                state = client.get("/api/state").json()
                assert state["status"] != "error",state
                if state["status"] == "finished": break
                time.sleep(.1)
            assert state["status"] == "finished",state
            counts = {k:state[k] for k in ("flows","immediate_alerts","review_cases","anomalies")}
            assert tuple(counts.values()) == (6,2,2,2)
            assert client.post("/api/replay",json={"action":"reset"}).json()["engine"] == "v1"
    if not research_parity:
        assert "xgboost" not in sys.modules and "research.opt_training" not in sys.modules
    return {"v1_default":True,"rf31_available":True,"source_root":str(ROOT),
            "raw_datasets_required":False,"mode_queue_configurations":comparisons,"queue_walkthrough":counts,
            "shap_additivity_passed":True,"research_parent_parity":bool(parent is not None),
            "uncertainty_pilot_available":True,"pilot_selected_model":pilot["selected"],"pilot_family_exclusions":len(pilot["holdouts"]),
            "runtime_fingerprint":FINGERPRINT,"artifact_sha256":sha256(ARTIFACT.read_bytes()).hexdigest(),
            "packages":{p:importlib.metadata.version(p) for p in ("numpy","pandas","scikit-learn","shap","joblib")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files-only",action="store_true")
    parser.add_argument("--research-parity",action="store_true",help="Also load the packaged research wrapper; install requirements-lock.txt first")
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    manifest = verify_files()
    result = {"packaged_files_verified":len(manifest["files_sha256"]),"no_training_or_threshold_tuning":True}
    if not args.files_only: result.update(verify_runtime(args.research_parity))
    text = json.dumps(result,indent=2)+"\n"
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(text,encoding="utf-8")
    print(text,end="")


if __name__ == "__main__": main()
