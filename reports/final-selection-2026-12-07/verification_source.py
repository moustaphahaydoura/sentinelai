"""Independent saved-decision, queue, nested-scope and artifact checks."""
from pathlib import Path
from hashlib import sha256
import json
import sys
import numpy as np
import pandas as pd

ROOT=(Path(__file__).resolve().parents[2] if Path(__file__).parent.name=="final-selection-2026-12-07"
      else Path(__file__).resolve().parents[1]/"outputs/sentinelai-main")
sys.path.insert(0,str(ROOT))
from research.final_selection import OUT,CACHE,SEEDS,MODES,read,save,development_data,digest
from research.final_core import scalar_operating_policies
from research.freeze import verify_freeze
from src.sentinel_experiments import feature_keys


def prediction(policy,score,novelty):
    p=score>=policy["attack"]
    if policy["kind"]=="or": p|=novelty>=policy["anomaly"]
    elif policy["kind"]=="conditional": p|=(score>=policy["floor"])&(novelty>=policy["anomaly"])
    else: assert policy["kind"]=="scalar"
    return p


def metric_check(y,p,expected):
    y,p=np.asarray(y,bool),np.asarray(p,bool)
    tn,fp,fn,tp=[int(v.sum()) for v in (~y&~p,~y&p,y&~p,y&p)]
    assert [tn,fp,fn,tp]==[expected[k] for k in ("tn","fp","fn","tp")]
    assert expected["n"]==len(y)
    for k,a,b in (("accuracy",tn+tp,len(y)),("precision",tp,tp+fp),("recall",tp,tp+fn),("f1",2*tp,2*tp+fp+fn),("fpr",fp,tn+fp)):
        assert abs(expected[k]-(a/b if b else 0.))<1e-12


recipe=read(OUT/"registration.json"); data=development_data(recipe)
frame=data["frame"]; counts={"detector_metrics":0,"inner_metrics":0,"queue_records":0,"family_metrics":0,"nested_splits":0}
strict=np.load(CACHE/"projection_sensitivity/memberships.npz")
reduced=frame.drop(columns=["dur","rate","sinpkt","dinpkt","sjit","djit","tcprtt","synack","ackdat"])
assert np.array_equal(strict["groups"],feature_keys(reduced).to_numpy(dtype=np.uint64))
strict_roles=[{k:strict[f"{i}_{k}"] for k in ("fit","tune","evaluation","outer_pool")} for i in range(5)]

for scope,seeds,roles,groups,outroot,cacheroot in [
    ("primary",SEEDS,data["plan"]["folds"],data["groups"],OUT,CACHE),
    ("projection",(42,),strict_roles,strict["groups"],OUT/"projection_sensitivity",CACHE/"projection_sensitivity")]:
    development=read(outroot/"development.json")
    assert development["historical_test_loaded"] is False
    for seed in seeds:
        pooled_queue_records=[]
        coverage=np.zeros(len(frame),int)
        with np.load(cacheroot/f"seed_{seed}/primary_flags.npz") as packed:
            all_primary={k:packed[k] for k in packed.files}
        for i,role in enumerate(roles):
            folder=cacheroot/f"seed_{seed}/fold_{i}"
            record=read(outroot/f"seed_{seed}_fold_{i}.json")
            pooled_queue_records.extend(record["queues"])
            with np.load(folder/"outer_scores.npz") as packed:
                scores={k:packed[k] for k in packed.files}
            policies=read(folder/"policies.json")
            assert np.array_equal(scores["rows"],role["evaluation"])
            coverage[role["evaluation"]]+=1
            for a,b in (("fit","tune"),("fit","evaluation"),("tune","evaluation")):
                assert not set(groups[role[a]])&set(groups[role[b]])
            memberships=np.load(folder/"inner_memberships.npz"); held=[]
            for j in range(3):
                tr,ca,va=[memberships[f"{j}_{k}"] for k in ("fit","calibrate","validation")]
                assert set(np.r_[tr,ca,va])==set(role["fit"])
                for a,b in ((tr,ca),(tr,va),(ca,va)):
                    assert not set(groups[a])&set(groups[b])
                assert not set(groups[np.r_[tr,ca,va]])&set(groups[np.r_[role["tune"],role["evaluation"]]])
                held.extend(va); counts["nested_splits"]+=1
                for r in record["selection"]["records"]:
                    p=np.load(folder/f"inner_{j}_{r['candidate']['id']}.npz")
                    assert str(p["recipe_hash"])==recipe["recipe_hash"]
                    for key,rows in (("fit",tr),("calibrate",ca),("validation",va)):
                        assert np.array_equal(p[key+"_rows"],rows)
                    policy=scalar_operating_policies(frame.iloc[ca].label.to_numpy(),p["calibration"],{"low":{"kind":"budget","target":.025}})["low"]
                    metric_check(frame.iloc[va].label.to_numpy(),p["validation"]>=policy["attack"],r["inner_metrics"][j]); counts["inner_metrics"]+=1
            assert sorted(held)==sorted(role["fit"].tolist())
            for key,only in (("feature_selected",False),("no_timing",True)):
                r=[r for r in record["selection"]["records"] if not only or r["candidate"]["subset"]=="drop_timing"]
                feasible=[v for v in r if v["metric"]["fpr"]<=.03]
                pool=feasible or r
                def rank(v):
                    priority=(-v["metric"]["recall"],v["metric"]["fpr"]) if feasible else (v["metric"]["fpr"],-v["metric"]["recall"])
                    return (*priority,31 if v["candidate"]["subset"]=="drop_timing" else 40,v["order"])
                assert min(pool,key=rank)["candidate"]==record["selection"][key]
            y=frame.iloc[role["evaluation"]].label.to_numpy(); cy=frame.iloc[role["tune"]].label.to_numpy()
            for name,ops in policies.items():
                key=name if name in {"rf_no_timing","rf_feature_selected"} else "base"
                for op,p in ops.items():
                    flags=prediction(p,scores[key+"|evaluation"],scores["global_if|evaluation"])
                    metric_check(y,flags,record["metrics"][name][op]); counts["detector_metrics"]+=1
                    if op in MODES: assert np.array_equal(flags,all_primary[name+"|"+op][role["evaluation"]])
                    if name in {"rf_retuned","rf_no_timing","rf_feature_selected","v2_conditional"} and op in {"low","maximum"}:
                        cal=prediction(p,scores[key+"|tune"],scores["global_if|tune"])
                        assert cal[cy==0].mean()<={"low":.025,"maximum":.18}[op]+1e-12
            qp=read(folder/"queue_policies.json")
            with np.load(folder/"queue_flags.npz") as packed:
                saved_q={k:packed[k] for k in packed.files}
            for q in record["queues"]:
                name,mode,operation,method=q["detector"],q["mode"],q["operation"],q["method"]
                key="base" if name=="rf_retuned" else name
                immediate=prediction(policies[name][mode],scores[key+"|evaluation"],scores["global_if|evaluation"])
                calalert=prediction(policies[name][mode],scores[key+"|tune"],scores["global_if|tune"])
                limits=qp[name][mode][operation]
                local={m:~immediate&(scores[(key if m=="rf_review" else m)+"|evaluation"]>=cutoff) for m,cutoff in limits.items()}
                local["service_unique_after_review"]=local["service_if"]&~local["rf_review"]
                local["review_plus_service"]=local["service_if"]|local["rf_review"]
                p=local[method]
                assert not (p&immediate).any()
                assert int(p.sum())==q["queued"]
                assert int((p&(y==1)).sum())==q["queue_attacks"]
                assert int((p&(y==0)).sum())==q["queue_normal"]
                assert int((~immediate&(y==1)).sum())==q["immediate_misses"]
                assert frame.iloc[role["evaluation"]].loc[p,"attack_cat"].value_counts().to_dict()==q["families"]
                if q["queued"]: assert abs(q["precision"]-q["queue_attacks"]/q["queued"])<1e-12
                else: assert q["precision"] is None
                if name=="rf_feature_selected" and mode=="low": assert np.array_equal(p,saved_q[operation+"|"+method])
                for m,cutoff in limits.items():
                    cp=~calalert&(scores[(key if m=="rf_review" else m)+"|tune"]>=cutoff)
                    kind,budget=operation.split("_")
                    if kind=="normal": cp&=cy==0; denominator=int((cy==0).sum())
                    else: denominator=len(cy)
                    assert cp.sum()<=int(np.floor(float(budget)*denominator+1e-12))
                counts["queue_records"]+=1
        assert np.all(coverage==1)
        for name,ops in development["seeds"][str(seed)]["metrics"].items():
            for mode in MODES:
                metric_check(frame.label.to_numpy(),all_primary[name+"|"+mode],ops[mode]); counts["detector_metrics"]+=1
        families=pd.read_csv(outroot/f"seed_{seed}_per_family.csv")
        for row in families.to_dict("records"):
            mask=frame.attack_cat.to_numpy()==row["attack_family"]
            metric_check(frame.label.to_numpy()[mask],all_primary[row["candidate"]+"|"+row["operation"]][mask],row)
            counts["family_metrics"]+=1
        pooled=pd.read_csv(outroot/f"seed_{seed}_queues.csv")
        for row in pooled.to_dict("records"):
            selected=[q for q in pooled_queue_records if all(q[k]==row[k] for k in ("detector","mode","operation","method"))]
            assert len(selected)==5
            for key in ("flows","attacks_total","normal_total","immediate_misses","nonalert_flows","queued","queue_attacks","queue_normal"):
                assert row[key]==sum(q[key] for q in selected)

for name,expected in read(OUT/"protected_files.json").items(): assert digest(ROOT/name)==expected,name
for name,expected in recipe["sources"].items(): assert digest(ROOT/"research"/name)==expected,name
final_role=data["plan"]["folds"][0]
membership=np.load(CACHE/"final/inner_memberships.npz")
final_selection=read(CACHE/"final/nested_selection.json")
held=[]
for j in range(3):
    tr,ca,va=[membership[f"{j}_{k}"] for k in ("fit","calibrate","validation")]
    assert set(np.r_[tr,ca,va])==set(final_role["outer_pool"])
    for a,b in ((tr,ca),(tr,va),(ca,va)):
        assert not set(data["groups"][a])&set(data["groups"][b])
    assert not set(data["groups"][np.r_[tr,ca,va]])&set(data["groups"][final_role["evaluation"]])
    held.extend(va); counts["nested_splits"]+=1
    for r in final_selection["records"]:
        p=np.load(CACHE/f"final/inner_{j}_{r['candidate']['id']}.npz")
        for key,rows in (("fit",tr),("calibrate",ca),("validation",va)): assert np.array_equal(p[key+"_rows"],rows)
        policy=scalar_operating_policies(frame.iloc[ca].label.to_numpy(),p["calibration"],{"low":{"kind":"budget","target":.025}})["low"]
        metric_check(frame.iloc[va].label.to_numpy(),p["validation"]>=policy["attack"],r["inner_metrics"][j]); counts["inner_metrics"]+=1
assert sorted(held)==sorted(final_role["outer_pool"].tolist())
assert read(OUT/"selection_evidence.json")["development_sha256"]==digest(OUT/"development.json")
verify_freeze(OUT/"candidate_freeze.json"); verify_freeze(OUT/"runtime_freeze.json")
from research.final_runtime import load_frozen,predict
bundle=load_frozen(OUT/"runtime_freeze.json",CACHE/"final/runtime_bundle.joblib")
config=read(OUT/"final_config.json")
assert bundle["rf"]["columns"]==config["alert_features"]
assert not set(config["alert_features"])&{"label","attack_cat","id","stcpb","dtcpb"}
calibration=frame.iloc[final_role["evaluation"]]
for mode,budget in (("low",.025),("maximum",.18)):
    p=predict(bundle,calibration,mode,review=True,service_investigation=True)
    assert p["alert"][calibration.label.to_numpy()==0].mean()<=budget+1e-12
    assert not (p["alert"]&(p["review"]|p["anomaly_investigation"])).any()
    assert not (p["review"]&p["anomaly_investigation"]).any()
assert read(OUT/"runtime_checks.json")["application_runtime_parity"]
assert read(OUT/"independent_data_assessment.json")["independent_validation_performed"] is False
output={**counts,"verifier_source_sha256":digest(Path(__file__)),"primary_estimator_seeds":list(SEEDS),"projection_sensitivity_seed":42,"each_seed_outer_rows":len(frame),
        "protected_files_unchanged":len(read(OUT/"protected_files.json")),"nested_feature_parameter_selection_verified":True,
        "queue_calibration_quotas_verified":True,"both_freezes_verified":True,"historical_evaluations":0,"independent_validation_performed":False}
save(OUT/"verification.json",output)
print(json.dumps(output,indent=2))
