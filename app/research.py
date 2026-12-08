"""Expose a compact view of the saved research evidence to the replay console."""
import json

from src.sentinel import ROOT


def load_research():
    root = ROOT / "reports" / "robust-ids"
    report = root / "pilot.json"
    if not report.is_file():
        return None
    evidence = json.loads(report.read_bytes())
    scopes = evidence["scopes"]
    closed = scopes["closed"]
    picked = closed["supervised_selection"]
    key = f"fpr_{evidence['config']['sensitivity_budget']:g}"

    def point(detector, name=key):
        policies = detector["operating_points"][name]
        return {field: policies["strict"][field] for field in ("fpr", "recall", "unknown_recall", "unknown_support")
                if field in policies["strict"]}

    calibrators = closed["supervised"][picked]["reliability"]
    reliability = {name: entry["test"] for name, entry in calibrators.items()}
    triage_file = root / "triage.json"
    triage = json.loads(triage_file.read_bytes()) if triage_file.is_file() else {}
    drift = [{"window": item["window"], "warning": item["data_shift_warning"], "measures": item["psi"]}
             for item in closed["drift_simulation"]]
    if triage:
        drift.append(triage["controlled_shift"])
    return {
        "selected": picked, "budget": evidence["config"]["sensitivity_budget"],
        "strict_test_rows": evidence["strict_test_rows"],
        "models": [{"name": name, **point(entry, "recall_0.95")}
                   for name, entry in closed["supervised"].items()],
        "families": [{"family": name, "count": row["n"]} for name, row in
                     closed["supervised"][picked]["operating_points"]["recall_0.95"]["strict"]["family_recall"].items()],
        "holdouts": [{"family": name, "supervised": point(scope["supervised"]["rf"]),
                      "hybrid": point(scope["strategies"]["or"]), "anomaly": point(scope["strategies"]["isolation"])}
                     for name, scope in scopes.items() if name != "closed"],
        "selective": [{"review_budget": float(budget), **{name: row["strict"][name]
                      for name in ("coverage", "selective_risk", "abstention", "recall", "attack_alert_or_review")}}
                      for budget, row in closed["selective_at_budget"].items()],
        "reliability": reliability,
        "replay": triage.get("replay", closed["illustrations"]["replay_examples"]),
        "drift": drift,
    }
