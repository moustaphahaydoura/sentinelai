"""SQLite incident history and exports."""
from contextlib import closing, nullcontext
from datetime import datetime, timezone
from io import BytesIO, StringIO
import csv
import json
import sqlite3
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.triage import SEVERITIES, severity


TRANSITIONS = {"Open": "Acknowledged", "Acknowledged": "Investigating", "Investigating": "Resolved"}
STEPS = ["Review the recorded flow and model evidence.", "Compare with recent activity for the simulated device.",
         "Validate the finding against independent logs before any operational action."]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path):
        self.path = path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn, conn:
            conn.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS incidents (
                    id INTEGER PRIMARY KEY, run TEXT NOT NULL, at TEXT NOT NULL, device TEXT NOT NULL,
                    decision TEXT NOT NULL, status TEXT NOT NULL, evidence TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS incidents_run ON incidents(run);
                CREATE INDEX IF NOT EXISTS incidents_run_device_status ON incidents(run,device,status);
                CREATE INDEX IF NOT EXISTS incidents_at ON incidents(at);
                CREATE TABLE IF NOT EXISTS timeline (
                    id INTEGER PRIMARY KEY, incident INTEGER NOT NULL REFERENCES incidents(id),
                    at TEXT NOT NULL, action TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS quarantine (
                    run TEXT NOT NULL, device TEXT NOT NULL, PRIMARY KEY(run,device)
                );
                CREATE INDEX IF NOT EXISTS timeline_incident ON timeline(incident,id);
            """)

    def connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def record(self, event):
        with closing(self.connect()) as conn, conn:
            cur = conn.execute("INSERT INTO incidents(run,at,device,decision,status,evidence) VALUES(?,?,?,?,'Open',?)",
                               (event["run"], event["at"], event["device"], event["decision"], json.dumps(event, allow_nan=False)))
            incident = cur.lastrowid
            conn.execute("INSERT INTO timeline(incident,at,action) VALUES(?,?,?)",
                         (incident, event["at"], "Detection recorded"))
            if conn.execute("SELECT 1 FROM quarantine WHERE run=? AND device=?", (event["run"], event["device"])).fetchone():
                conn.execute("INSERT INTO timeline(incident,at,action) VALUES(?,?,?)",
                             (incident, event["at"], "Device already marked as simulated quarantine; replay scoring continues"))
            return incident

    @staticmethod
    def where(run=None, status=None, query="", device=None, decision=None, severity=None, start=None, end=None):
        clauses, params = [], []
        for column, value in (("run", run), ("status", status), ("device", device), ("decision", decision)):
            if value is not None:
                clauses.append(f"{column}=?")
                params.append(value)
        for operator, value in ((">=", start), ("<=", end)):
            if value is not None:
                clauses.append(f"at{operator}?")
                params.append(value)
        if severity:
            clauses.append("(" + SEVERITY_SQL + ")=?")
            params.append(severity)
        query = query.strip().casefold()
        if query.startswith("sa-") and query[3:].isdigit():
            clauses.append("id=?")
            number = int(query[3:])
            params.append(number if number <= 2**63 - 1 else -1)
        elif query:
            clauses.append("instr(lower(CAST(id AS TEXT)||' '||device||' '||decision||' '||status||' '||"
                           f"({DEVICE_LABEL_SQL})||' '||({DECISION_LABEL_SQL})||' '||"
                           "coalesce(json_extract(evidence,'$.scenario'),'')),?)>0")
            params.append(query)
        return " AND ".join(clauses) or "1", params

    def list(self, run=None, status=None, query="", limit=150, offset=0, _conn=None, **filters):
        where, params = self.where(run=run, status=status, query=query, **filters)
        sql = f"SELECT * FROM incidents WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?"
        with (nullcontext(_conn) if _conn else closing(self.connect())) as conn:
            return [self.unpack(row) for row in conn.execute(sql, [*params, limit, offset])]

    def statistics(self, _conn=None, **filters):
        where, params = self.where(**filters)
        with (nullcontext(_conn) if _conn else closing(self.connect())) as conn:
            rows = conn.execute(f"SELECT device,status,decision,({SEVERITY_SQL}) AS severity,count(*) AS n "
                                f"FROM incidents WHERE {where} GROUP BY device,status,decision,severity", params)
            stats = {"total": 0, "active": 0, "severities": dict.fromkeys(SEVERITIES, 0),
                     "statuses": dict.fromkeys([*TRANSITIONS, "Resolved"], 0), "devices": {}}
            for row in rows:
                stats["total"] += row["n"]
                stats["severities"][row["severity"]] += row["n"]
                stats["statuses"][row["status"]] += row["n"]
                if row["status"] != "Resolved":
                    stats["active"] += row["n"]
                    dev = stats["devices"].setdefault(row["device"], {"active": 0, "severity": "Low"})
                    dev["active"] += row["n"]
                    if SEVERITIES.index(row["severity"]) < SEVERITIES.index(dev["severity"]):
                        dev["severity"] = row["severity"]
            return stats

    def page(self, limit=80, offset=0, **filters):
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN")
            return {"items": self.list(limit=limit, offset=offset, _conn=conn, **filters),
                    "statistics": self.statistics(_conn=conn, **filters), "limit": limit, "offset": offset}

    @staticmethod
    def unpack(row):
        record = json.loads(row["evidence"])
        record.pop("raw_features", None)
        record.update(id=row["id"], status=row["status"])
        record["severity"], record["severity_reason"] = severity(record)
        if record.get("challenge"):
            record.pop("truth", None)
            record.pop("family", None)
        return record

    def get(self, incident, reveal=False):
        with closing(self.connect()) as conn:
            row = conn.execute("SELECT * FROM incidents WHERE id=?", (incident,)).fetchone()
            if row is None:
                return None
            record = self.unpack(row)
            if reveal:
                raw = json.loads(row["evidence"])
                record.update(truth=raw["truth"], family=raw["family"])
            events = conn.execute("SELECT at,action FROM timeline WHERE incident=? ORDER BY id", (incident,))
            record["timeline"] = [dict(event) for event in events]
            record["quarantined"] = bool(conn.execute("SELECT 1 FROM quarantine WHERE run=? AND device=?",
                                                     (row["run"], row["device"])).fetchone())
            return record

    def active(self, run):
        with closing(self.connect()) as conn:
            return conn.execute("SELECT count(*) FROM incidents WHERE run=? AND status!='Resolved'", (run,)).fetchone()[0]

    def model_features(self, incident):
        with closing(self.connect()) as conn:
            row = conn.execute("SELECT evidence FROM incidents WHERE id=?", (incident,)).fetchone()
            return json.loads(row["evidence"]).get("raw_features")

    def cache_explanation(self, incident, explanation):
        with closing(self.connect()) as conn, conn:
            conn.execute("UPDATE incidents SET evidence=json_set(evidence,'$.explanation',json(?)) WHERE id=?",
                         (json.dumps(explanation, allow_nan=False), incident))

    def quarantines(self, run):
        with closing(self.connect()) as conn:
            return [row["device"] for row in conn.execute("SELECT device FROM quarantine WHERE run=?", (run,))]

    def advance(self, incident, status):
        current = next(key for key, value in TRANSITIONS.items() if value == status)
        with closing(self.connect()) as conn, conn:
            changed = conn.execute("UPDATE incidents SET status=? WHERE id=? AND status=?", (status, incident, current))
            if not changed.rowcount:
                return False
            conn.execute("INSERT INTO timeline(incident,at,action) VALUES(?,?,?)", (incident, now(), status))
            return True

    def add_note(self, incident, text):
        with closing(self.connect()) as conn, conn:
            conn.execute("INSERT INTO timeline(incident,at,action) VALUES(?,?,?)",
                         (incident, now(), "Analyst note: " + text))

    def quarantine(self, incident, enabled=True):
        with closing(self.connect()) as conn, conn:
            # Acquire the writer lock before reading so concurrent requests remain idempotent.
            conn.execute("BEGIN IMMEDIATE")
            record = conn.execute("SELECT run,device FROM incidents WHERE id=?", (incident,)).fetchone()
            if enabled:
                cur = conn.execute("INSERT OR IGNORE INTO quarantine(run,device) VALUES(?,?)", tuple(record))
            else:
                cur = conn.execute("DELETE FROM quarantine WHERE run=? AND device=?", tuple(record))
            if cur.rowcount:
                conn.execute("INSERT INTO timeline(incident,at,action) SELECT id,?,? FROM incidents WHERE run=? AND device=?",
                             (now(), "Simulated quarantine " + ("applied" if enabled else "released"), *tuple(record)))


SEVERITY_SQL = """CASE WHEN decision='known' THEN
    CASE WHEN coalesce(json_extract(evidence,'$.experimental'),0)=0
    AND json_extract(evidence,'$.anomaly_score') >= json_extract(evidence,'$.thresholds.anomaly')
    THEN 'Critical' ELSE 'High' END WHEN decision='anomaly' THEN 'Medium' ELSE 'Low' END"""

# Include the labels analysts see as well as the stored endpoint/decision IDs.
# The same predicate drives history rows, statistics and CSV exports.
DEVICE_LABEL_SQL = """CASE device WHEN 'library' THEN 'Library Lab'
    WHEN 'research' THEN 'Research Lab' WHEN 'admin' THEN 'Admin Office'
    WHEN 'dns' THEN 'DNS Services' ELSE device END"""
DECISION_LABEL_SQL = """CASE decision WHEN 'known' THEN 'Suspected attack'
    WHEN 'review' THEN 'Needs review' WHEN 'anomaly' THEN 'Anomaly' ELSE decision END ||
    CASE WHEN json_extract(evidence,'$.experimental')=1 THEN
    CASE decision WHEN 'known' THEN ' Immediate attack alert' WHEN 'review' THEN ' RF score review'
    WHEN 'anomaly' THEN ' Anomaly investigation' ELSE '' END ELSE '' END"""


def summary(record):
    if record.get("experimental"):
        phrases = {"known": "Experimental RF immediate attack alert: the frozen supervised cutoff was crossed",
                   "anomaly": "Experimental anomaly investigation queue: the service IF normal-reference rank crossed its cutoff; this is not an immediate attack alert",
                   "review": "Experimental RF score review queue: the review cutoff was crossed without an immediate attack alert"}
        return phrases[record["decision"]] + "."
    phrases = {"known": "Supervised score crossed the attack threshold",
               "anomaly": "Isolation Forest crossed the anomaly threshold",
               "review": "Supervised score entered the investigation band"}
    return phrases[record["decision"]] + "."


def export_csv(records):
    fields = ["id", "at", "source", "scenario", "device", "decision", "status", "risk", "severity", "severity_reason", "attack_score",
              "anomaly_score", "anomaly_score_kind", "rule_flag", "latency_ms", "mode", "model_profile", "engine", "version",
              "experimental", "queue", "immediate_alert", "review_enabled", "service_investigation_enabled", "truth", "family"]
    output = StringIO()
    writer = csv.DictWriter(output, fields, extrasaction="ignore")
    writer.writeheader()
    for record in records:
        # Keep spreadsheet applications from interpreting exported text as formulas.
        writer.writerow({key: "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                         else value for key, value in record.items()})
    return output.getvalue()


def export_pdf(record):
    output = BytesIO()
    document = SimpleDocTemplate(output, title=f"SentinelAI Incident {record['id']}",
                                 leftMargin=52, rightMargin=52, topMargin=48, bottomMargin=48)
    styles = getSampleStyleSheet()
    styles["Heading1"].textColor = colors.HexColor("#0B273D")
    styles["Heading2"].textColor = colors.HexColor("#007D75")
    content = []

    def add(text, style="BodyText"):
        content.append(Paragraph(escape(str(text)), styles[style]))

    add("SENTINELAI / INCIDENT REPORT", "Heading2")
    add(f"Incident SA-{record['id']:05d}", "Heading1")
    add(f"{record['status']} · {record['severity']} priority · {record['at']}")
    add(record["severity_reason"])
    add(f"{record['device']} · {record['source']} · {record['scenario']}")
    add(f"Profile {record['model_profile']} · Mode {record['mode']} · Model {record['version']}")
    add(f"Simulated quarantine {'applied' if record['quarantined'] else 'inactive'}")
    content.append(Spacer(1, 12))
    add("Detection evidence", "Heading2")
    add(summary(record))
    add(f"Supervised attack score {record['attack_score']:.3f} (threshold {record['thresholds']['attack']:.3f}).")
    if record.get("anomaly_score") is None:
        add("Optional anomaly investigation was disabled. No anomaly rank was computed.")
    else:
        name = "Service IF normal-reference rank" if record.get("experimental") else "Isolation Forest score"
        add(f"{name} {record['anomaly_score']:.3f} (threshold {record['thresholds']['anomaly']:.3f}).")
    if record.get("experimental"):
        add(f"EXPERIMENTAL · {record['queue']} · RF review {'enabled' if record['review_enabled'] else 'disabled'} · service investigation {'enabled' if record['service_investigation_enabled'] else 'disabled'}.")
        add("Controlled offline benchmark use only. No independent validation or live-network protection is claimed.")
    add("Device identities are simulated. Timestamps mark replay, and quarantine is a local simulation.")
    add("Scores are not calibrated attack probabilities. Severity is a triage policy, not a model prediction.")
    if record.get("explanation"):
        add("TreeSHAP contributions to the supervised score", "Heading2")
        for item in record["explanation"]["shap"][:5]:
            add(f"{item['label']} ({item['value']}): {item['effect']:+.3f}")
        comparisons = record["explanation"]["normal_comparison"]
        if comparisons:
            add("Normal training traffic comparison", "Heading2")
            for item in comparisons[:3]:
                add(f"{item['label']}: {item['value']:.4g} (normal 5th–95th percentile {item['p05']:.4g}–{item['p95']:.4g})")
    add("Investigation timeline", "Heading2")
    for event in record["timeline"]:
        add(f"{event['at']} · {event['action']}")
    add("Defensive investigation", "Heading2")
    for step in STEPS:
        add(step)
    document.build(content)
    return output.getvalue()
