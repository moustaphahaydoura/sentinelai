"""Final research report, minimal runtime export and measured readiness checks."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess
import time
import xml.etree.ElementTree as ET

import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from research.final_selection import ROOT, OUT, CACHE, BASE, DETECTORS, SEEDS, MODES, read, save, digest, preserve
from research.freeze import verify_freeze, freeze_candidate
from research.protocol import counts_metrics
from research.final_runtime import predict, load_frozen

NAMES={"rf_original":"Original RF recipe","rf_retuned":"Retuned RF","v1_hybrid":"V1 hybrid recipe",
       "v2_conditional":"V2 conditional","rf_no_timing":"Nested no-timing RF","rf_feature_selected":"Nested feature-selected RF"}
QNAMES={"rf_review":"RF score review","service_if":"Service IF","global_if":"Global IF",
        "service_unique_after_review":"Service IF beyond RF review","review_plus_service":"RF review + service IF"}


def pct(x): return "N/A" if x is None or not np.isfinite(x) else f"{100*x:.2f}%"
def table(headers,rows):
    return "\n".join(["| "+" | ".join(headers)+" |","| "+" | ".join(["---"]*len(headers))+" |"]+
                     ["| "+" | ".join(map(str,r))+" |" for r in rows])


def export_runtime(data):
    verify_freeze(OUT/"candidate_freeze.json")
    snapshot,artifact=OUT/"runtime_freeze.json",CACHE/"final/runtime_bundle.joblib"
    if snapshot.exists():
        verify_freeze(snapshot)
        if (OUT/"runtime_checks.json").exists(): return read(OUT/"runtime_checks.json")
    model=joblib.load(CACHE/"final/experimental_detector.joblib")
    payload={"format":"sentinel-experimental-runtime-v1","rf":model.rf,"global_if":model.global_if,
             "service_if":model.service_if,"service_reference":model.service_reference,
             "policies":model.policies,"queues":model.queues,"metadata":model.metadata}
    if snapshot.exists(): payload=load_frozen(snapshot,artifact)
    else: joblib.dump(payload,artifact,compress=3)
    if_parameters={"global_IF":model.global_if["global"]["model"].get_params(),
        "service_global":model.service_if["global"]["model"].get_params(),
        "service_local":{key:m["model"].get_params() for key,m in model.service_if["local"].items()},
        "effective_max_samples":{"global_IF":int(model.global_if["global"]["model"].max_samples_),
            "service_global":int(model.service_if["global"]["model"].max_samples_),
            "service_local":{key:int(m["model"].max_samples_) for key,m in model.service_if["local"].items()}},
        "normal_reference_counts":{"global":len(model.service_reference["global"]),
            "local":{key:len(v) for key,v in model.service_reference["local"].items()}},
        "RF_encoded_features":model.rf["pre"].get_feature_names_out().tolist(),
        "fitted_preprocessing_state":"Exact categories, means, scales and normal references are stored in the hash-frozen model artifact."}
    save(OUT/"fitted_component_parameters.json",if_parameters)
    role=data["plan"]["folds"][0]
    tune=data["frame"].iloc[role["evaluation"]]
    selected=[]
    for label in (0,1): selected.extend(tune.loc[tune.label==label].sample(64,random_state=20261209).index.tolist())
    for key in model.service_reference["local"]: selected.extend(tune.loc[tune.service==key].head(2).index.tolist())
    cases=tune.loc[sorted(set(selected))].drop(columns=["label","attack_cat"]).copy()
    extra=cases.iloc[:2].copy(); extra["service"]="synthetic_unseen_service"
    cases=pd.concat([cases,extra],ignore_index=True)
    expected={}
    for mode in MODES:
        for review,service in ((False,False),(True,True)):
            key=f"{mode}|review={review}|service={service}"
            a=model.predict(cases,mode,review,service); b=predict(payload,cases,mode,review,service)
            for field in ("attack_score","alert","review","anomaly_investigation"):
                assert np.allclose(a[field],b[field],rtol=0,atol=1e-12)
            if service: assert np.allclose(a["normal_reference_rank"],b["normal_reference_rank"],rtol=0,atol=1e-12)
            expected[key]=b
    if not snapshot.exists():
        freeze_candidate(BASE/"protocol.json",OUT/"final_config.json",OUT/"frozen_thresholds.json",OUT/"selection_evidence.json",
                         [artifact,Path(__file__).with_name("final_runtime.py"),OUT/"candidate_freeze.json"],snapshot)
    # This subprocess uses the application's unchanged runtime environment, without XGBoost.
    work=ROOT.parents[1]/"work"
    input_csv,output=work/"final-runtime-smoke-input.csv",work/"final-runtime-smoke-output.json"
    cases.to_csv(input_csv,index=False)
    completed=subprocess.run([str(ROOT/".venv/Scripts/python.exe"),"-m","research.final_runtime","--snapshot",str(snapshot),
        "--artifact",str(artifact),"--input-csv",str(input_csv),"--output",str(output)],cwd=ROOT,capture_output=True,text=True)
    if completed.returncode: raise RuntimeError("Application runtime smoke failed: "+completed.stderr)
    actual=read(output)
    assert not actual["runtime_modules"]["xgboost_loaded"]
    assert not actual["runtime_modules"]["research_training_loaded"]
    for key,r in expected.items():
        for field in ("attack_score","alert","review","anomaly_investigation"):
            assert np.allclose(np.asarray(actual[key][field]),r[field],rtol=0,atol=1e-12)
    checks={"rows":len(cases),"synthetic_unseen_service_rows":2,"modes":list(MODES),
            "research_wrapper_parity":True,"application_runtime_parity":True,"xgboost_required":False,
            "training_module_imported_in_runtime":False,"automatic_response":False,
            "scope":"Contract/serialization checks on development feature examples and two synthetic fallback examples; not an independent performance evaluation."}
    save(OUT/"runtime_checks.json",checks)
    return checks


def derived_queue_results(result):
    rows,projections=[] , []
    for seed in SEEDS:
        info=result["seeds"][str(seed)]
        detector="rf_feature_selected"
        low=info["metrics"][detector]["low"]
        curve=info["matched"][detector]["frontier"]
        for q in info["queues"]:
            if q["detector"]!=detector or q["mode"]!="low": continue
            if q["method"] in {"rf_review","service_if","global_if"}:
                # Counterfactual promotion of already registered queues. No new cutoff fitting.
                m=counts_metrics([low["tn"]-q["queue_normal"],low["fp"]+q["queue_normal"],
                                  low["fn"]-q["queue_attacks"],low["tp"]+q["queue_attacks"]])
                matched_recall=float(np.interp(m["fpr"],[p["fpr"] for p in curve],[p["recall"] for p in curve]))
                rows.append({"seed":seed,"queue_method":q["method"],"operation":q["operation"],
                             **{k:v for k,v in m.items() if k!="confusion_matrix"},
                             "RF_interpolated_recall_at_same_fpr":matched_recall,
                             "scope":"Diagnostic promotion of frozen queue decisions, not a new selected detector"})
            if q["operation"]=="normal_0.005":
                ar=q["queue_attacks"]/q["attacks_total"]; nr=q["queue_normal"]/q["normal_total"]
                for prevalence in (.001,.01,.05):
                    volume=prevalence*ar+(1-prevalence)*nr
                    projections.append({"seed":seed,"method":q["method"],"assumed_input_attack_prevalence":prevalence,
                        "projected_queue_precision":prevalence*ar/volume if volume else None,
                        "projected_cases_per_1000_input_flows":1000*volume,
                        "scope":"Hypothetical prior shift with unchanged class-conditional rates, not measured SOC performance"})
    pd.DataFrame(rows).to_csv(OUT/"queue_promotion_metrics.csv",index=False)
    pd.DataFrame(projections).to_csv(OUT/"queue_prevalence_scenarios.csv",index=False)
    return rows,projections


def figures(result):
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.spines.top":False,"axes.spines.right":False})
    fig,axes=plt.subplots(1,2,figsize=(13,5),layout="constrained")
    names=("rf_retuned","v2_conditional","rf_no_timing","rf_feature_selected")
    for n in names:
        for i,s in enumerate(SEEDS):
            curve=result["seeds"][str(s)]["matched"][n]["frontier"]
            axes[0].plot([100*p["fpr"] for p in curve],[100*p["recall"] for p in curve],
                         color={"rf_retuned":"#64748b","v2_conditional":"#b45309","rf_no_timing":"#2563eb","rf_feature_selected":"#059669"}[n],
                         alpha=.55,label=NAMES[n] if i==0 else None)
    axes[0].set(xlim=(0,5),ylim=(65,95),xlabel="False-positive rate (%)",ylabel="Attack recall (%)",title="Tuning-frozen frontier interpolation · all seeds")
    axes[0].legend(fontsize=8)
    for i,n in enumerate(names):
        values=[100*result["seeds"][str(s)]["metrics"][n]["low"]["recall"] for s in SEEDS]
        axes[1].scatter([i]*3,values,s=40)
        axes[1].plot([i-.15,i+.15],[np.mean(values)]*2,color="#111827")
    axes[1].set_xticks(range(len(names)),[NAMES[n].replace(" ","\n") for n in names],fontsize=9)
    axes[1].set(ylabel="Low-mode recall (%)",title="Estimator-seed consistency · same five folds")
    axes[1].grid(axis="y",alpha=.15)
    fig.suptitle("Nested grouped development validation · no independent-data claim",fontsize=14)
    fig.savefig(OUT/"nested_comparison.png",dpi=160); plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(12,5),layout="constrained")
    for ax,op,title in zip(axes,("normal_0.005","cases_0.005"),("0.5% normal-calibration budget","0.5% total-case calibration budget")):
        q=[r for r in result["seeds"]["42"]["queues"] if r["detector"]=="rf_feature_selected" and r["mode"]=="low" and r["operation"]==op and r["method"] in {"rf_review","service_if","global_if"}]
        x=np.arange(len(q)); normal=[r["queue_normal"] for r in q]; attack=[r["queue_attacks"] for r in q]
        ax.barh(x,normal,label="Normal cases",color="#cbd5e1")
        ax.barh(x,attack,left=normal,label="RF-missed attacks",color="#0891b2")
        ax.set_yticks(x,[QNAMES[r["method"]] for r in q]); ax.set_xlabel("Measured cases · canonical 107,740-row evaluation")
        ax.set_title(title,fontsize=11); ax.legend(fontsize=8)
    fig.suptitle("Investigation usefulness and analyst workload · immediate alerts excluded",fontsize=14)
    fig.savefig(OUT/"queue_workload.png",dpi=160); plt.close(fig)


def report(data):
    result=read(OUT/"development.json"); strict=read(OUT/"projection_sensitivity/development.json")
    config=read(OUT/"final_config.json"); registration=read(OUT/"registration.json")
    runtime=export_runtime(data); snapshot=verify_freeze(OUT/"runtime_freeze.json")
    promotion,projections=derived_queue_results(result)
    architecture=config["architecture"]
    canonical=result["seeds"]["42"]; strict_metrics=strict["seeds"]["42"]["metrics"]
    gates=config["development_gates"][architecture]
    strict_ok=strict_metrics[architecture]["low"]["fpr"]<=.03 and strict_metrics[architecture]["low"]["recall"]>=strict_metrics["rf_retuned"]["low"]["recall"]
    family_frames={s:pd.read_csv(OUT/f"seed_{s}_per_family.csv") for s in SEEDS}
    strict_family=pd.read_csv(OUT/"projection_sensitivity/seed_42_per_family.csv")
    strict_drops=[]
    for family in strict_family.attack_family.unique():
        if family=="Normal": continue
        a=strict_family[(strict_family.candidate==architecture)&(strict_family.operation=="low")&(strict_family.attack_family==family)].iloc[0]
        b=strict_family[(strict_family.candidate=="rf_retuned")&(strict_family.operation=="low")&(strict_family.attack_family==family)].iloc[0]
        if a.n>=100: strict_drops.append({"family":family,"delta":float(a.recall-b.recall),"support":int(a.n)})
    strict_family_ok=all(r["delta"]>=-.02 for r in strict_drops)
    suites=ET.parse(OUT/"regression_tests.xml").getroot().findall("testsuite") if (OUT/"regression_tests.xml").exists() else []
    tests={k:sum(int(s.attrib.get(k,0)) for s in suites) for k in ("tests","failures","errors","skipped")}
    ready=bool(gates["eligible"] and strict_ok and strict_family_ok and runtime["application_runtime_parity"] and tests["tests"]>0 and not(tests["failures"]+tests["errors"]))
    readiness={"architecture":architecture,"controlled_offline_experimental_integration_ready":ready,"production_or_live_network_ready":False,
        "independent_validation_performed":False,"primary_gates_passed":gates["eligible"],"projection_sensitivity_direction_and_FPR_passed":bool(strict_ok),
        "projection_supported_family_gate_passed":strict_family_ok,"projection_family_deltas":strict_drops,
        "runtime_without_XGBoost_passed":runtime["application_runtime_parity"],"regression":tests,
        "conditions":"Explicit experimental mode, frozen artifact/schema, benchmark-only claims, optional queues disabled by default, no automatic response. Website adapter/UX still requires a separate authorized integration task."}
    save(OUT/"readiness.json",readiness)
    protected=preserve(record=True); figures(result)
    feature_counts=Counter(f["selection"]["feature_selected"]["id"] for f in result["folds"])
    def metrics_table(seedinfo,names=DETECTORS,modes=MODES):
        return table(["Mode","Detector","Accuracy","Precision","Recall","F1","FPR","TN, FP, FN, TP"],
          [[m,NAMES[n],*[pct(seedinfo["metrics"][n][m][k]) for k in ("accuracy","precision","recall","f1","fpr")],
            ", ".join(f"{seedinfo['metrics'][n][m][k]:,}" for k in ("tn","fp","fn","tp"))] for m in modes for n in names])
    def matched_table(seedinfo):
        return table(["Detector","Recall @1% FPR","Recall @3% FPR","Recall @5% FPR","FPR @90% recall","FPR @95% recall"],
          [[NAMES[n],*[pct(seedinfo["matched"][n]["recall_at_fpr"][str(t)]) for t in (.01,.03,.05)],
            *[pct(seedinfo["matched"][n]["fpr_at_recall"][str(t)]) for t in (.9,.95)]] for n in DETECTORS])
    queue_rows=[q for q in canonical["queues"] if q["detector"]==architecture and q["mode"]=="low"]
    qselected=[q for q in queue_rows if q["operation"] in {"normal_0.005","cases_0.005"}]
    qlookup={(q["operation"],q["method"]):q for q in queue_rows}
    qr,qs,qu=[qlookup[("normal_0.005",m)] for m in ("rf_review","service_if","service_unique_after_review")]
    qc_review,qc_service=[qlookup[("cases_0.005",m)] for m in ("rf_review","service_if")]
    queue_verdict=("RF score review is the stronger first investigation path on known development attacks." if
                   (qc_review["precision"] or 0)>(qc_service["precision"] or 0) else
                   "Queue ordering depends on the measured case-budget results; no operational superiority is established.")
    summaries=[]
    for n in DETECTORS:
        records=[result["seeds"][str(s)]["metrics"][n]["low"] for s in SEEDS]
        summaries.append([NAMES[n],*[pct(np.mean([r[k] for r in records])) for k in ("accuracy","precision","recall","f1","fpr")],
                          f"{min(r['fp'] for r in records):,}–{max(r['fp'] for r in records):,}",f"{min(r['fn'] for r in records):,}–{max(r['fn'] for r in records):,}"])
    selected_ci=result["paired_seed_group_delta_95"].get(architecture)
    recall_gains=[f["metrics"][architecture]["low"]["recall"]-f["metrics"]["rf_retuned"]["low"]["recall"] for f in result["folds"]]
    matched_means={n:float(np.mean([result["seeds"][str(s)]["matched"][n]["recall_at_fpr"]["0.03"] for s in SEEDS])) for n in (architecture,"rf_retuned")}
    fuzzer_means={n:float(np.mean([family_frames[s][(family_frames[s].candidate==n)&(family_frames[s].operation=="low")&(family_frames[s].attack_family=="Fuzzers")].iloc[0].recall for s in SEEDS])) for n in (architecture,"rf_retuned")}
    paragraphs=["# SentinelAI final experimental model selection — 7 December 2026",
      f"Recommended frozen candidate: **{NAMES[architecture]}**, final fitted feature/parameter choice **{config['candidate']['id']}**. Controlled offline experimental integration ready: **{ready}**. Production/live-network readiness: **False**. Independent validation performed: **False**.",
      "The website, deployed V1 models and every previous research artifact remain unchanged. This report evaluates the final selection procedure, exports an inference-only artifact compatible with the existing application environment, and freezes its exact inputs, parameters, modes and queues. It does not claim a newly untouched test or real-network validation.",
      "## Decision and evidence",
      table(["Detector","Mean accuracy","Mean precision","Mean recall","Mean F1","Mean FPR","FP range across seeds","Miss range across seeds"],summaries),
      f"The selected procedure improves Low-mode recall in **{sum(v>0 for v in recall_gains)}/{len(recall_gains)}** outer fold/seed comparisons, with gains of **{100*min(recall_gains):.3f} to {100*max(recall_gains):.3f} percentage points**. At a matched 3% FPR, mean interpolated recall is **{pct(matched_means[architecture])}**, versus **{pct(matched_means['rf_retuned'])}** for retuned RF. The fixed Low operating points primarily improve recall; they do not establish a reduction in false positives.",
      f"Fuzzer recall remains a major weakness: **{pct(fuzzer_means[architecture])}**, versus **{pct(fuzzer_means['rf_retuned'])}** for retuned RF. These are development binary-detection slices. Better known-family performance does not establish attack-family classification or zero-day detection.",
      f"Feature/parameter selections across 15 primary outer evaluations: `{dict(feature_counts)}`. The final model uses **{len(config['alert_features'])}** alert inputs. Selection of features and RF settings occurred only inside each fitting role; outer tuning labels set operating cutoffs; outer evaluation measured them. The primary architecture gates pass: **{gates['eligible']}**. The separate 31-input grouped sensitivity passes direction/FPR checks: **{bool(strict_ok)}**, supported-family checks: **{strict_family_ok}**.",
      "Readiness is limited to a controlled offline experimental adapter/feature flag with benchmark-only labels and no automatic response. The current application is not wired to this artifact. Queues remain disabled by default. Independent compatible data, feature extraction and operational workload validation are required before a production or live-network claim.",
      f"{queue_verdict} At the 0.5% normal-calibration budget, canonical RF review recovers {qr['queue_attacks']:,} misses with {qr['queue_normal']:,} normal cases; service IF recovers {qs['queue_attacks']:,} with {qs['queue_normal']:,} normal cases. Beyond RF review, service IF adds {qu['queue_attacks']:,} attacks and {qu['queue_normal']:,} normal cases. Retain service IF as an optional, separately labelled anomaly research view; it is not evidence for immediate attack alerts or automatic response.",
      "## Protocol, seeds and selection boundaries",
      f"Protocol fingerprint `{registration['baseline_protocol_fingerprint']}`; primary split digest `{registration['split_semantic_sha256']}`; registered recipe `{registration['recipe_hash']}`. All 107,740 development rows retain their original order and five fixed outer grouped roles. Seeds 42/1729/2026 vary RF/IF estimators while keeping partitions fixed, isolating estimator randomness. They are not 3N independent records or independent new split populations.",
      "Within each outer fitting role, three disjoint group splits have fitting/calibration/validation roles. Four registered candidates cross all 40 versus 31 non-timing-group inputs with RF_v1 versus RF_leaf2 settings. Inner calibration sets a 2.5% FPR cutoff; inner validation ranks recall under 3% FPR, then lower FPR, fewer features and registered order. A separate no-timing-only procedure selects between the two 31-input settings. Both preprocessors and estimators see only fitting rows. Original seed 42 fitting caches are reused read-only only when membership and configuration match, with SHA256 origins recorded.",
      "After selection, refit on outer fitting rows. Outer tuning sets Low 2.5% calibration FPR, Balanced maxF1 and Maximum 18% calibration FPR, plus fixed rate ladders. Outer evaluation never chooses that fold's parameters/features/cutoffs. Original RF/V1 are unchanged recipes refitted on each fitting role, not global deployed weights (which would have seen some evaluation groups). Seed 42 baseline counts exactly reproduce the preserved grouped results. All other seeds repeat the same recipes.",
      "The architecture gate requires Low FPR≤3% for every estimator seed, no mean recall regression against retuned RF, and no mean family recall drop>2 percentage points for support≥100. Eligible procedures rank by mean recall, then FPR and registered simplicity. The 31-group sensitivity informs readiness and is not used to retune the registered procedures. This is staged development model selection, not an unbiased new confirmation of the winning architecture.",
      "## Primary comparison: canonical estimator seed 42",
      "Confusions are [[TN,FP],[FN,TP]]. All headline misses and false positives concern immediate alerts, regardless of later investigation.",metrics_table(canonical),
      "## Matched false-positive rates and recall",
      "The table interpolates nondominated outer points from tuning-frozen policy ladders. Values represent expected randomized mixtures, not measured integer confusions or deployable exact-rate cutoffs. Original RF/V1 have sparse three-mode ladders; fully retuned RF is the stronger comparator. No evaluation labels select a new threshold.",matched_table(canonical),
      "![Nested model comparison](nested_comparison.png)",
      "## Fold/seed consistency and uncertainty",
      table(["Seed","Fold","Joint feature/parameter choice","No-timing-only choice","Selected Low recall","Selected Low FPR","Selected minus retuned recall (pp)"],
            [[f["seed"],f["fold"],f["selection"]["feature_selected"]["id"],f["selection"]["no_timing"]["id"],pct(f["metrics"]["rf_feature_selected"]["low"]["recall"]),pct(f["metrics"]["rf_feature_selected"]["low"]["fpr"]),
              f"{100*(f['metrics']['rf_feature_selected']['low']['recall']-f['metrics']['rf_retuned']['low']['recall']):+.3f}"] for f in result["folds"]]),
      table(["Detector","Seed","Low recall","Low FPR","Matched 3%-FPR recall"],
            [[NAMES[n],s,pct(result["seeds"][str(s)]["metrics"][n]["low"]["recall"]),pct(result["seeds"][str(s)]["metrics"][n]["low"]["fpr"]),pct(result["seeds"][str(s)]["matched"][n]["recall_at_fpr"]["0.03"])] for n in DETECTORS for s in SEEDS]),
      table(["Procedure","Metric","Absolute 95% interval","Delta vs retuned RF 95% interval (pp)"],
            [[NAMES[n],k,f"[{pct(ci['candidate'][k][0])}, {pct(ci['candidate'][k][1])}]",f"[{100*ci['delta'][k][0]:+.3f}, {100*ci['delta'][k][1]:+.3f}]"] for n,ci in result["paired_seed_group_delta_95"].items() for k in ("accuracy","precision","recall","f1","fpr")]),
      "Intervals use 200 paired group-and-estimator-seed bootstrap replicates of fixed OOF predictions. Groups are resampled jointly across seeds and estimator seeds resampled, preserving repeated-row dependence. They do not include full retraining, architecture-selection/adaptive research uncertainty or new-site dependence. Absolute intervals use aggregated bootstrap confusion counts across sampled estimators; integer confusions are reported separately per seed. Three estimator seeds provide limited stochastic coverage.",
      "## Per-family detection",
      "Family metrics are binary detection slices, not attack-family predictions. Support is one development population, not three multiplied copies. Intervals below are conditional and not simultaneous family guarantees.",
      table(["Family","Support","Mean retuned RF recall","Mean no-timing recall","Mean feature-selected recall","Selected recall 95% interval","Selected minus RF 95% interval (pp)"],
            [[family,entry["support"],*[pct(np.mean([family_frames[s][(family_frames[s].candidate==n)&(family_frames[s].operation=="low")&(family_frames[s].attack_family==family)].iloc[0].recall for s in SEEDS])) for n in ("rf_retuned","rf_no_timing","rf_feature_selected")],
              f"[{pct(entry['candidate_recall'][0])}, {pct(entry['candidate_recall'][1])}]",f"[{100*entry['recall_delta'][0]:+.3f}, {100*entry['recall_delta'][1]:+.3f}]"] for family,entry in result["per_family_intervals_95"]["rf_feature_selected"].items()]),
      "## Reduced-input grouped sensitivity",
      "A separate five-fold seed 42 run groups by the 31 retained inputs before all fitting/tuning/nested selection. It refits all comparators and redoes feature/parameter selection, preventing retained-input equivalents from crossing roles. This changes memberships, so it is reported separately and never pooled with the primary fixed protocol. It is still the same source capture and is not independent validation.",metrics_table(strict["seeds"]["42"],modes=("low",)),matched_table(strict["seeds"]["42"]),
      table(["Supported family","Strict selected minus retuned recall (pp)","Support"],[[r["family"],f"{100*r['delta']:+.3f}",r["support"]] for r in strict_drops]),
      "## Investigation usefulness and analyst workload",
      "All queues exclude immediate alerts. Normal-calibration budgets 0.1/0.25/0.5/1% are fractions of all tuning normals after removing alerts. The separate 0.5% total-case budget uses the eligible score distribution without attack labels. Ties cannot exceed calibration quota; actual evaluation counts can differ. Comparing only attacks queued would ignore benign workload and the background attack fraction among RF nonalerts.",
      table(["Calibration budget","Method","Cases","RF-missed attacks","Normal cases","Precision","RF miss recovery","Cases/1000 flows","Enrichment vs random nonalerts"],
            [[q["operation"],QNAMES[q["method"]],q["queued"],q["queue_attacks"],q["queue_normal"],pct(q["precision"]),pct(q["missed_attack_recovery"]),f"{q['cases_per_1000_flows']:.2f}",f"{q['enrichment_vs_random_nonalerts']:.2f}×" if q["enrichment_vs_random_nonalerts"] is not None else "N/A"] for q in qselected]),
      "Counts above are canonical seed 42 observations. All seeds, budgets and per-fold family counts are retained in the queue CSV/JSON evidence. Service IF beyond review excludes cases already sent to RF score review; the union deduplicates both. No investigation catch erases an immediate miss. Any analyst time projection would require an explicit time/case assumption; no actual SOC analyst throughput was measured.",
      "![Investigation workload](queue_workload.png)",
      "### If investigation cases were immediate alerts",
      "This is a diagnostic promotion of the already registered queues, with no new cutoff fitting. Compare its measured confusion counts with the tuning-frozen RF ladder at the same realized FPR. The RF comparison recall is interpolated, so it has no integer confusion matrix. A queue that prioritizes interesting anomalies does not automatically justify attack alerts or automated containment.",
      table(["Promoted queue","Budget","Actual recall","Actual FPR","FP","Misses","RF interpolated recall at same FPR"],
            [[QNAMES[r["queue_method"]],r["operation"],pct(r["recall"]),pct(r["fpr"]),r["fp"],r["fn"],pct(r["RF_interpolated_recall_at_same_fpr"])] for r in promotion if r["seed"]==42 and r["operation"] in {"normal_0.005","cases_0.005"}]),
      "### Prevalence and workload sensitivity",
      "The benchmark has a much larger attack fraction than ordinary traffic may have. The following is a hypothetical prior-shift calculation assuming class-conditional queue rates transfer unchanged. It is not measured operational performance or independent validation; changes in traffic/attack mix can invalidate it.",
      table(["Queue","Assumed input attack prevalence","Projected queue precision","Projected cases/1000 flows"],
            [[QNAMES[r["method"]],pct(r["assumed_input_attack_prevalence"]),pct(r["projected_queue_precision"]),f"{r['projected_cases_per_1000_input_flows']:.2f}"] for r in projections if r["seed"]==42 and r["method"] in {"rf_review","service_if","service_unique_after_review"}]),
      "## Exact frozen model and inference artifact",
      f"Final architecture: `{architecture}`; selected configuration `{config['candidate']['id']}`. Final fitting rows **{config['fit_rows']:,}**, separate calibration rows **{config['tune_rows']:,}**. Inner selection uses only final fitting groups. Final calibration is not a performance estimate. RF training uses 4 workers; the stored inference forest uses 1 worker for deterministic summation.",
      "Alert features, in fitted order:\n\n```json\n"+json.dumps(config["alert_features"],indent=2)+"\n```",
      "Excluded explicit timing group:\n\n```json\n"+json.dumps(config["excluded_timing_features"],indent=2)+"\n```",
      "The name no-timing means removal of the registered nine-field group only. Retained sload/dload are time-derived load measures, and ct_* counters still require connection-history semantics. This is not a time-free or stateless extractor, and TTL is retained.",
      "Exact RF parameters:\n\n```json\n"+json.dumps(config["alert_parameters"],indent=2)+"\n```",
      table(["Mode","RF attack cutoff","Immediate IF cutoff","RF review cutoff","Service IF queue rank cutoff"],
            [[m,repr(config["modes"][m]["attack"]),repr(config["modes"][m]["anomaly"]),repr(config["queues"][m]["rf_review"]),repr(config["queues"][m]["service_if"])] for m in MODES]),
      f"Service IF features: `{config['service_IF_features']}`. Spec: `{config['service_IF_spec']}`. Supported normal-reference services: `{config['service_IF_contexts']}`. Contexts require 400 normal fitting rows and 100 normal reference rows, with global fallback. Enabling this optional model requires **{len(config['required_features_with_service_IF'])}** union inputs; alert-only RF requires **{len(config['alert_features'])}**. Normal ranks are not attack probabilities. Missing/nonfinite fields are rejected, not imputed to zero.",
      "Exact global/local IF estimator parameters, effective sampling caps, normal-reference sizes and encoded RF column names are documented in fitted_component_parameters.json. Fitted scaling/category/reference arrays are preserved exactly inside the frozen inference artifact.",
      f"Canonical runtime freeze: `{snapshot['candidate_fingerprint']}` at `{snapshot['frozen_utc']}`. Research-parent freeze: `candidate_freeze.json`. Inference artifact: `data/processed/{OUT.name}/final/runtime_bundle.joblib`; SHA256 `{digest(CACHE/'final/runtime_bundle.joblib')}`. The runtime snapshot covers the artifact, exact configuration, thresholds, selection evidence, minimal inference source and parent freeze. `verify_snapshot` rejects changed inputs before deserializing the model.",
      f"Runtime checks: `{runtime}`. The unchanged application Python environment loaded and executed the pure inference bundle without XGBoost or research training modules. Default mode is Low; RF review and service investigation are disabled by default. With both enabled, priority is immediate alert, then RF review, then nonoverlapping service investigation. No automatic response is implemented. This is an experimental adapter contract, not a silent replacement of the existing release.",
      "## Independent validation data availability",
      "No compatible independent validation table is present locally. Only original UNSW development/historical CSVs and their derived artifacts are available; no independent captures were downloaded/evaluated. The historical test was not reopened for performance evaluation. The complete source assessment is independent_data_assessment.json.",
      "The publisher identifies the larger UNSW CSVs as the source of the standard partitions; extra rows or re-extractions from that source do not establish new-capture/site independence. [UNSW source](https://research.unsw.edu.au/projects/unsw-nb15-dataset).",
      "Independent capture candidates are publicly listed: [CIC-IDS2017](https://www.unb.ca/cic/datasets/ids-2017.html) supplies PCAP/CICFlowMeter data, and [ToN_IoT](https://research.unsw.edu.au/projects/toniot-datasets) supplies a different testbed's network captures/Zeek data. Their published extraction formats are not an audited native 31/40-input adapter. Matching field names alone would not verify units, flow direction, context windows or label alignment. This compatibility conclusion is an engineering assessment, not a cross-dataset model result.",
      "[UQ collections](https://staff.itee.uq.edu.au/marius/NIDS_datasets/) publish NetFlow/CICFlowMeter variants with different feature formats. UNSW-derived variants retain source lineage; other-source variants may support a future common-extractor study. Publisher listings were checked, but large-file downloads and schema/extractor parity were not validated in this stage. No missing fields were zero-filled to manufacture an evaluation.",
      "## Tests, preservation and remaining limitations",
      f"Research/backend regression results: `{tests}`. Frontend evidence is in frontend_tests.txt. Protected pre-existing files: **{protected['files_checked']}**, changed: **{len(protected['changed'])}**. Historical evaluations in this run: **0**. No website/model replacement, push or merge occurred.",
      "New implementation: research/final_selection.py, final_core.py, final_model.py, final_runtime.py, final_reporting.py, research/FINAL_SELECTION.md and tests/test_final_selection.py. All new evidence is in this run's report directory; large fitting and frozen models remain Git-ignored. artifact_manifest.json hashes this evidence. [Reproduction instructions](../../research/FINAL_SELECTION.md).",
      "The development benchmark has already guided earlier research. Fixed-fold/multiple-seed consistency and the projection-group sensitivity strengthen internal evidence but do not produce independent confirmation. Raw/encoded grouping is not capture-time, host or session separation. Rare-family intervals, conditional bootstrap assumptions, dataset prevalence, extractor portability and live alert/queue budgets remain limitations. The recommendation is controlled experimental integration only when the stated gates/checks pass; real-network deployment needs independent compatible data and a separately authorized implementation."]
    if (OUT/"verification.json").exists():
        paragraphs.append("Separate saved-evidence verification: `"+str(read(OUT/"verification.json"))+"`. [Verification source](verification_source.py) recomputes decisions, metrics, queue quotas, memberships and preservation from saved development evidence. Run it with the pinned research Python from the repository root; it performs no model fitting or historical evaluation.")
    (OUT/"REPORT.md").write_text("\n\n".join(paragraphs)+"\n",encoding="utf-8")
    paths=[p for p in OUT.rglob("*") if p.is_file() and p.name!="artifact_manifest.json"]
    paths += [p for p in CACHE.rglob("*") if p.is_file()]
    paths += list((ROOT/"research").glob("final_*.py"))+[ROOT/"research/FINAL_SELECTION.md",ROOT/"tests/test_final_selection.py"]
    save(OUT/"artifact_manifest.json",{"created_utc":datetime.now(timezone.utc).isoformat(),"files_sha256":{str(p.relative_to(ROOT)).replace("\\","/"):digest(p) for p in sorted(paths)}})
