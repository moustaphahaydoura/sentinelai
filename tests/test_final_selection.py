import joblib
import numpy as np
import pandas as pd
import pytest

from research.opt_training import GROUPS
from research.final_core import (fit_rf, rf_scores, select_candidate, scalar_operating_policies, alerts,
    queue_cutoff, queue_flags, queue_metrics, paired_seed_group_intervals)
from research.final_model import ExperimentalDetector


@pytest.fixture
def frame():
    rng=np.random.default_rng(3)
    df=pd.DataFrame({c:rng.random(80) for c in sum(GROUPS.values(),[])})
    for c in ("proto","service","state"): df[c]=np.tile(["a","b"],40)
    df["label"]=np.tile([0,1],40); df["attack_cat"]=np.where(df.label==0,"Normal","Fuzzers")
    return df


def test_joint_feature_choice_uses_only_supplied_inner_validation_metrics():
    rows=[{"candidate":{"id":"full","subset":"all"},"order":0,"metric":{"recall":.8,"fpr":.02},"outer_recall":1.},
          {"candidate":{"id":"reduced","subset":"drop_timing"},"order":1,"metric":{"recall":.85,"fpr":.025},"outer_recall":0.}]
    assert select_candidate(rows)[0]["id"]=="reduced"
    assert select_candidate(rows,True)[0]["id"]=="reduced"
    rows[1]["metric"]["fpr"]=.04
    assert select_candidate(rows)[0]["id"]=="full"


def test_seed_control_and_timing_feature_exclusion(frame):
    candidate={"id":"tiny","subset":"drop_timing","params":{"id":"tiny","type":"rf","n_estimators":8,"max_depth":3}}
    a,b=fit_rf(frame,candidate,42),fit_rf(frame,candidate,42)
    assert len(a["columns"])==31 and not set(a["columns"]) & set(GROUPS["timing"])
    assert np.array_equal(rf_scores(a,frame),rf_scores(b,frame))
    assert a["model"].random_state==42


def test_queue_cutoff_respects_ties_and_denominator():
    s=np.array([.1,.3,.5,.8,.8,1.])
    cutoff=queue_cutoff(s,np.ones(6,bool),6,.2)
    assert (s>=cutoff).sum()<=1
    assert cutoff==1.
    assert queue_cutoff(np.ones(6),np.ones(6,bool),6,.2)==2.


def test_queue_excludes_alerts_and_does_not_erase_misses():
    y=np.array([0,0,1,1]); immediate=np.array([0,1,0,1],bool)
    q=queue_flags(np.array([.9,.9,.9,.9]),.8,immediate)
    metric=queue_metrics(y,q,immediate)
    assert metric["immediate_misses"]==1 and metric["queue_attacks"]==1
    assert metric["queue_normal"]==1 and metric["enrichment_vs_random_nonalerts"]==1.
    with pytest.raises(ValueError): queue_metrics(y,np.ones(4,bool),immediate)


def test_typed_scalar_policy_has_correct_semantics():
    y=np.array([0,0,1,1]); scores=np.array([.1,.4,.6,.9])
    p=scalar_operating_policies(y,scores,{"low":{"kind":"budget","target":0}})["low"]
    assert p["kind"]=="scalar" and p["score_space"]=="uncalibrated_RF_binary_score"
    assert not alerts(p,scores)[y==0].any()


def test_bootstrap_keeps_identical_seed_predictions_paired():
    y=np.array([0,0,1,1,0,1]); flags=np.array([[0,0,1,0,0,1]]*3,bool)
    ci=paired_seed_group_intervals(y,flags,flags,np.arange(6),replicates=12)
    assert ci["delta"]["recall"]==[0.,0.] and ci["delta"]["fpr"]==[0.,0.]
    assert 0<=ci["candidate"]["recall"][0]<=ci["candidate"]["recall"][1]<=1


def test_serialized_experimental_detector_rejects_missing_required_fields(frame,tmp_path):
    candidate={"id":"tiny","subset":"drop_timing","params":{"id":"tiny","type":"rf","n_estimators":8,"max_depth":3}}
    rf=fit_rf(frame,candidate,42)
    p={"low":{"kind":"scalar","attack":.7,"anomaly":2.,"floor":0.}}
    detector=ExperimentalDetector(rf,None,{"columns":GROUPS["timing"]},None,p,{"low":{"rf_review":.4,"service_if":.99}},{})
    path=tmp_path/"detector.joblib"; joblib.dump(detector,path); loaded=joblib.load(path)
    reduced=frame.drop(columns=GROUPS["timing"])
    result=loaded.predict(reduced,review=True)
    assert not (result["alert"] & result["review"]).any()
    assert np.array_equal(result["alert"],detector.predict(frame)["alert"])
    with pytest.raises(ValueError,match="Missing required"): loaded.predict(reduced,service_investigation=True)
    with pytest.raises(ValueError,match="Missing required"): loaded.predict(reduced.drop(columns=["sttl"]))
    with pytest.raises(ValueError,match="Nonfinite"): loaded.predict(reduced.assign(sttl=np.inf))


def test_existing_training_only_loader_boundary_is_preserved(monkeypatch):
    import research.final_selection as workflow
    calls=[]
    monkeypatch.setattr(workflow,"initialize",lambda:{})
    def stop(_): calls.append("training-only-loader"); raise RuntimeError("stop")
    monkeypatch.setattr(workflow,"development_data",stop)
    monkeypatch.setattr("sys.argv",["final-selection","--phase","register"])
    with pytest.raises(RuntimeError,match="stop"): workflow.main()
    assert calls==["training-only-loader"]


def test_projection_sensitivity_groups_timing_variants_together(frame):
    import research.final_selection as workflow
    # Pair otherwise identical observations whose explicit timing fields differ.
    base=frame.iloc[::2].copy().reset_index(drop=True)
    twin=base.copy()
    twin[GROUPS["timing"]]=twin[GROUPS["timing"]]+.25
    both=pd.concat([base,twin],ignore_index=True)
    both["label"]=np.tile([0,1],40)
    both["attack_cat"]=np.where(both.label==0,"Normal","Fuzzers")
    strict=workflow.sensitivity_data({"frame":both})
    assert strict["strict_projection"]
    assert np.array_equal(strict["groups"][:40],strict["groups"][40:])
    assert np.array_equal(strict["plan"]["assignment"][:40],strict["plan"]["assignment"][40:])


def test_minimal_runtime_matches_typed_research_wrapper(frame):
    from research.final_runtime import predict
    candidate={"id":"tiny","subset":"drop_timing","params":{"id":"tiny","type":"rf","n_estimators":8,"max_depth":3}}
    rf=fit_rf(frame,candidate,42)
    p={"low":{"kind":"scalar","attack":.7,"anomaly":2.,"floor":0.}}
    q={"low":{"rf_review":.4,"service_if":.99}}
    model=ExperimentalDetector(rf,None,None,None,p,q,{})
    payload={"rf":rf,"global_if":None,"service_if":None,"service_reference":None,"policies":p,"queues":q}
    a,b=model.predict(frame,review=True),predict(payload,frame,review=True)
    for k in ("attack_score","alert","review","anomaly_investigation"): assert np.array_equal(a[k],b[k])


def test_minimal_runtime_rejects_tampered_frozen_artifact(tmp_path):
    import hashlib,json
    from research.final_runtime import load_frozen
    artifact=tmp_path/"runtime.joblib"
    joblib.dump({"format":"sentinel-experimental-runtime-v1"},artifact)
    files={str(artifact.resolve()):hashlib.sha256(artifact.read_bytes()).hexdigest()}
    snapshot={"files_sha256":files,"candidate_fingerprint":hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()}
    path=tmp_path/"freeze.json"; path.write_text(json.dumps(snapshot))
    assert load_frozen(path,artifact)["format"]=="sentinel-experimental-runtime-v1"
    artifact.write_bytes(b"changed")
    with pytest.raises(ValueError,match="Frozen artifact changed"): load_frozen(path,artifact)
