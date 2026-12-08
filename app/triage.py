"""Explainable analyst priority policy; does not alter model decisions or metrics."""

SEVERITIES = ("Critical", "High", "Medium", "Low")


def severity(record):
    if record.get("experimental"):
        if record["decision"] == "known":
            return "High", "Frozen experimental Random Forest crossed its attack cutoff. Anomaly evidence does not promote this priority."
        if record["decision"] == "anomaly":
            return "Medium", "Optional service-specific anomaly investigation case, separate from immediate attack alerts."
        return "Low", "Optional Random Forest score review case, separate from immediate attack alerts."
    if record["decision"] == "known":
        if record["anomaly_score"] >= record["thresholds"]["anomaly"]:
            return "Critical", "Both supervised and anomaly thresholds were crossed. Prioritize investigation."
        return "High", "The supervised attack threshold was crossed. Validate against independent evidence."
    if record["decision"] == "anomaly":
        return "Medium", "Unusual traffic crossed the anomaly threshold; this alone does not establish an attack."
    return "Low", "The supervised score entered the review band without crossing either alert threshold."
