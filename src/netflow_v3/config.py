"""Load the versioned experiment configuration and validate dataset roles."""
from pathlib import Path
import json


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "experiments/netflow-v3/pilot.json"
DEFAULT_INPUT = ROOT / "data/raw/netflow-v3"
MIRROR = "https://huggingface.co/datasets/keys-i/netFlow"
PARTITIONS = {
    "primary": ("train", "validation", "test"),
    "external": ("adapt", "test"),
    "auxiliary": ("train", "test"),
}


def load_config(path=DEFAULT_CONFIG):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    if not 0 < config["target_validation_fpr"] < 1:
        raise ValueError("target_validation_fpr must be between zero and one")
    if min(config["chunk_rows"], config["behavior_seconds"], config["max_training_rows_per_class_per_domain"]) < 1:
        raise ValueError("Chunk size, behavior window and training cap must be positive")
    if config["embargo_seconds"] < config["behavior_seconds"]:
        raise ValueError("The embargo must cover the behavior lookback")

    roles = [domain["role"] for domain in config["domains"].values()]
    if roles.count("primary") != 1 or roles.count("external") < 1 or roles.count("auxiliary") > 1:
        raise ValueError("Configure one primary domain, external domains and at most one auxiliary domain")
    for name, domain in config["domains"].items():
        cuts = domain["cuts"]
        if (len(cuts) != len(PARTITIONS[domain["role"]]) - 1
                or sorted(set(cuts)) != cuts or not all(0 < cut < 1 for cut in cuts)):
            raise ValueError(f"{name}: cuts must be distinct ordered fractions for the domain role")
        if not 0 < domain["block_rows"] <= domain["stride"]:
            raise ValueError(f"{name}: block_rows must be between one and stride")
    return config
