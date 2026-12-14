"""Minimal frozen experimental inference: runtime dependencies only, no training."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from research.freeze import resolve_snapshot_path

CATEGORICAL = {"proto","service","state"}


def verify_snapshot(path):
    snapshot=json.loads(Path(path).read_text(encoding="utf-8"))
    for name,expected in snapshot["files_sha256"].items():
        if sha256(resolve_snapshot_path(snapshot,name).read_bytes()).hexdigest()!=expected: raise ValueError("Frozen artifact changed: "+name)
    calculated=sha256(json.dumps(snapshot["files_sha256"],sort_keys=True).encode()).hexdigest()
    if calculated!=snapshot["candidate_fingerprint"]: raise ValueError("Candidate fingerprint differs")
    return snapshot


def load_frozen(snapshot_path,artifact_path):
    snapshot=verify_snapshot(snapshot_path)
    path=Path(artifact_path).resolve()
    covered = {resolve_snapshot_path(snapshot,name).resolve() for name in snapshot["files_sha256"]}
    if path not in covered: raise ValueError("Artifact not covered by freeze")
    bundle=joblib.load(path)
    if bundle.get("format")!="sentinel-experimental-runtime-v1": raise ValueError("Unsupported experimental format")
    return bundle


def _raw_if(single,frame,columns):
    return -single["model"].score_samples(single["pre"].transform(frame[columns]))


def _service_rank(bundle,frame):
    model,reference=bundle["service_if"],bundle["service_reference"]
    values=_raw_if(model["global"],frame,model["columns"])
    result=np.searchsorted(reference["global"],values,side="right")/len(reference["global"])
    for key,ref in reference["local"].items():
        mask=frame.service.to_numpy()==key
        if mask.any(): result[mask]=np.searchsorted(ref,_raw_if(model["local"][key],frame.loc[mask],model["columns"]),side="right")/len(ref)
    return result


def predict(bundle,frame,mode="low",review=False,service_investigation=False):
    if mode not in bundle["policies"]: raise ValueError("Unknown operating mode")
    if not isinstance(frame,pd.DataFrame): raise TypeError("A cleaned feature DataFrame is required")
    rf,policy=bundle["rf"],bundle["policies"][mode]
    needed=set(rf["columns"])
    if policy["kind"]!="scalar": needed.update(bundle["global_if"]["columns"])
    if service_investigation: needed.update(bundle["service_if"]["columns"])
    missing=sorted(needed-set(frame.columns))
    if missing: raise ValueError("Missing required features: "+", ".join(missing))
    if frame[list(needed)].isna().any().any(): raise ValueError("Missing feature values")
    numeric=[c for c in needed if c not in CATEGORICAL]
    if not np.isfinite(frame[numeric].to_numpy(dtype=float)).all(): raise ValueError("Nonfinite numeric features")
    score=rf["model"].predict_proba(rf["pre"].transform(frame[rf["columns"]]))[:,1]
    immediate=score>=policy["attack"]
    if policy["kind"]!="scalar":
        n=_raw_if(bundle["global_if"]["global"],frame,bundle["global_if"]["columns"])
        if policy["kind"]=="conditional": immediate|=(score>=policy["floor"])&(n>=policy["anomaly"])
        elif policy["kind"]=="or": immediate|=n>=policy["anomaly"]
        else: raise ValueError("Unsupported policy")
    limits=bundle["queues"][mode]
    reviewed=~immediate&(score>=limits["rf_review"]) if review else np.zeros(len(frame),bool)
    rank=_service_rank(bundle,frame) if service_investigation else None
    investigate=~immediate&~reviewed&(rank>=limits["service_if"]) if service_investigation else np.zeros(len(frame),bool)
    return {"attack_score":score,"alert":immediate,"review":reviewed,"anomaly_investigation":investigate,
            "normal_reference_rank":rank,"score_is_calibrated_attack_probability":False,"automatic_response":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot",required=True); parser.add_argument("--artifact",required=True)
    parser.add_argument("--input-csv",required=True); parser.add_argument("--output",required=True)
    args=parser.parse_args()
    bundle=load_frozen(args.snapshot,args.artifact)
    frame=pd.read_csv(args.input_csv,float_precision="round_trip")
    result={}
    for mode in bundle["policies"]:
        for review,service in ((False,False),(True,True)):
            key=f"{mode}|review={review}|service={service}"
            r=predict(bundle,frame,mode,review,service)
            result[key]={k:v.tolist() if isinstance(v,np.ndarray) else v for k,v in r.items()}
    import sys
    result["runtime_modules"]={"xgboost_loaded":"xgboost" in sys.modules,"research_training_loaded":"research.opt_training" in sys.modules}
    Path(args.output).write_text(json.dumps(result,allow_nan=False),encoding="utf-8")


if __name__=="__main__": main()
