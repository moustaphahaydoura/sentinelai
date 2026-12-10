import pytest

from app.triage import SEVERITIES, severity


def v1_record(decision, anomaly_score=0.2, anomaly_cutoff=0.6, **extra):
    record = {
        "decision": decision,
        "anomaly_score": anomaly_score,
        "thresholds": {"attack": 0.5, "anomaly": anomaly_cutoff},
    }
    record.update(extra)
    return record


def experimental_record(decision, **extra):
    record = {"experimental": True, "decision": decision}
    record.update(extra)
    return record


@pytest.mark.parametrize(
    "record, expected",
    [
        (v1_record("known", anomaly_score=0.9), "Critical"),
        (v1_record("known", anomaly_score=0.1), "High"),
        (v1_record("anomaly", anomaly_score=0.9), "Medium"),
        (v1_record("review"), "Low"),
    ],
)
def test_v1_priority_levels(record, expected):
    assert severity(record)[0] == expected


def test_anomaly_score_equal_to_cutoff_counts_as_crossed():
    record = v1_record("known", anomaly_score=0.6, anomaly_cutoff=0.6)
    assert severity(record)[0] == "Critical"


def test_anomaly_score_just_below_cutoff_is_not_critical():
    record = v1_record("known", anomaly_score=0.5999, anomaly_cutoff=0.6)
    assert severity(record)[0] == "High"


@pytest.mark.parametrize(
    "decision, expected",
    [("known", "High"), ("anomaly", "Medium"), ("review", "Low")],
)
def test_experimental_priority_levels(decision, expected):
    assert severity(experimental_record(decision))[0] == expected


def test_experimental_attack_is_never_promoted_to_critical():
    record = experimental_record("known", anomaly_score=0.99, thresholds={"anomaly": 0.1})
    assert severity(record)[0] == "High"


@pytest.mark.parametrize("label", ["Normal", "Exploits", "Fuzzers", 0, 1])
def test_ground_truth_label_does_not_change_priority(label):
    without_label = severity(v1_record("known", anomaly_score=0.1))
    with_label = severity(v1_record("known", anomaly_score=0.1, label=label, attack_cat=label))
    assert with_label == without_label


@pytest.mark.parametrize(
    "record",
    [
        v1_record("known", anomaly_score=0.9),
        v1_record("known"),
        v1_record("anomaly"),
        v1_record("review"),
        experimental_record("known"),
        experimental_record("anomaly"),
        experimental_record("review"),
    ],
)
def test_every_result_is_a_valid_level_with_a_reason(record):
    level, reason = severity(record)
    assert level in SEVERITIES
    assert isinstance(reason, str) and reason.strip()
