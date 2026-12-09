"""The UQ v3 header and the positive list of model inputs."""
import re


V3_FIELDS = tuple("""
IPV4_SRC_ADDR IPV4_DST_ADDR L4_SRC_PORT L4_DST_PORT PROTOCOL L7_PROTO
IN_BYTES OUT_BYTES IN_PKTS OUT_PKTS FLOW_DURATION_MILLISECONDS
TCP_FLAGS CLIENT_TCP_FLAGS SERVER_TCP_FLAGS DURATION_IN DURATION_OUT MIN_TTL MAX_TTL
LONGEST_FLOW_PKT SHORTEST_FLOW_PKT MIN_IP_PKT_LEN MAX_IP_PKT_LEN
SRC_TO_DST_SECOND_BYTES DST_TO_SRC_SECOND_BYTES RETRANSMITTED_IN_BYTES
RETRANSMITTED_IN_PKTS RETRANSMITTED_OUT_BYTES RETRANSMITTED_OUT_PKTS
SRC_TO_DST_AVG_THROUGHPUT DST_TO_SRC_AVG_THROUGHPUT NUM_PKTS_UP_TO_128_BYTES
NUM_PKTS_128_TO_256_BYTES NUM_PKTS_256_TO_512_BYTES NUM_PKTS_512_TO_1024_BYTES
NUM_PKTS_1024_TO_1514_BYTES TCP_WIN_MAX_IN TCP_WIN_MAX_OUT ICMP_TYPE ICMP_IPV4_TYPE
DNS_QUERY_ID DNS_QUERY_TYPE DNS_TTL_ANSWER FTP_COMMAND_RET_CODE
FLOW_START_MILLISECONDS FLOW_END_MILLISECONDS SRC_TO_DST_IAT_MIN SRC_TO_DST_IAT_MAX
SRC_TO_DST_IAT_AVG SRC_TO_DST_IAT_STDDEV DST_TO_SRC_IAT_MIN DST_TO_SRC_IAT_MAX
DST_TO_SRC_IAT_AVG DST_TO_SRC_IAT_STDDEV Label Attack
""".split())

ENDPOINTS = ("IPV4_SRC_ADDR", "IPV4_DST_ADDR")
PORTS = ("L4_SRC_PORT", "L4_DST_PORT")
START = "FLOW_START_MILLISECONDS"
END = "FLOW_END_MILLISECONDS"
EXPORTED_DURATION = "FLOW_DURATION_MILLISECONDS"
FLOW_NUMERIC = (
    "IN_BYTES", "OUT_BYTES", "IN_PKTS", "OUT_PKTS",
    "MIN_IP_PKT_LEN", "MAX_IP_PKT_LEN", "LONGEST_FLOW_PKT", "SHORTEST_FLOW_PKT",
)
READ_FIELDS = (
    *ENDPOINTS, *PORTS, START, END, EXPORTED_DURATION, "PROTOCOL", *FLOW_NUMERIC, "Label", "Attack",
)
FLOW_FEATURES = (
    *FLOW_NUMERIC, "duration_ms", "protocol_tcp", "protocol_udp", "protocol_icmp", "protocol_other",
)
BEHAVIOR_FEATURES = (
    *FLOW_FEATURES, "outbound_byte_fraction", "outbound_packet_fraction", "has_return_packets",
    "source_recent_flows", "destination_recent_flows", "source_recent_bytes",
)
ALIGNABLE_FEATURES = (*FLOW_NUMERIC, "duration_ms", "source_recent_flows", "destination_recent_flows", "source_recent_bytes")
FEATURE_SETS = {"flow": FLOW_FEATURES, "behavior": BEHAVIOR_FEATURES}


def validate_header(columns):
    """Recognize the entire v3 header while reading only the required projection."""
    aliases = {column.strip().lstrip("\ufeff"): column for column in columns}
    if len(aliases) != len(columns):
        raise ValueError("Duplicate input columns after header normalization")
    missing = set(V3_FIELDS) - aliases.keys()
    if missing:
        raise ValueError(f"Incomplete UQ NetFlow v3 schema. Missing {', '.join(sorted(missing))}")
    return aliases


def normalize_category(value):
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def coarse_family(domain, native_category, label):
    normalized = normalize_category(native_category)
    if label == 0:
        return "benign"
    if re.search(r"\b(?:dos|ddos|denial of service)\b", normalized):
        return "denial_of_service"
    return f"{domain}:{normalized}"
