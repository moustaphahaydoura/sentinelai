"""SQLite incident history and exports."""
from contextlib import closing
from datetime import datetime, timezone
from io import BytesIO, StringIO
import csv
import json
import sqlite3
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


TRANSITIONS = {"Open": "Acknowledged", "Acknowledged": "Investigating", "Investigating": "Resolved"}
STEPS = ["Review the recorded flow and model evidence.", "Compare with recent activity for the simulated device.",
         "Validate the finding against independent logs before any operational action."]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn, conn:
            conn.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS incidents (
                    id INTEGER PRIMARY KEY, run TEXT NOT NULL, at TEXT NOT NULL, device TEXT NOT NULL,
                    decision TEXT NOT NULL, status TEXT NOT NULL, evidence TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS incidents_run ON incidents(run);
                CREATE TABLE IF NOT EXISTS timeline (
                    id INTEGER PRIMARY KEY, incident INTEGER NOT NULL REFERENCES incidents(id),
                    at TEXT NOT NULL, action TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS quarantine (
                    run TEXT NOT NULL, device TEXT NOT NULL, PRIMARY KEY(run,device)
                );
            """)

    def connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def record(self, event):
        with closing(self.connect()) as conn, conn:
            cur = conn.execute("INSERT INTO incidents(run,at,device,decision,status,evidence) VALUES(?,?,?,?,'Open',?)",
                               (event["run"], event["at"], event["device"], event["decision"], json.dumps(event, allow_nan=False)))
            incident = cur.lastrowid
            conn.execute("INSERT INTO timeline(incident,at,action) VALUES(?,?,?)",
                         (incident, event["at"], "Detection recorded"))
            return incident

    def list(self, run=None, status=None, query="", limit=150, offset=0):
        query = query.casefold()
        if query.startswith("sa-") and query[3:].isdigit():
            query = str(int(query[3:]))
        sql = ("SELECT * FROM incidents WHERE (? IS NULL OR run=?) AND (? IS NULL OR status=?) "
               "AND (?='' OR instr(lower(CAST(id AS TEXT)||' '||device||' '||decision||' '||status),?)>0) "
               "ORDER BY id DESC LIMIT ? OFFSET ?")
        with closing(self.connect()) as conn:
            return [self.unpack(row) for row in conn.execute(sql, (run, run, status, status, query, query, limit, offset))]

    @staticmethod
    def unpack(row):
        record = json.loads(row["evidence"])
        record.pop("raw_features", None)
        record.update(id=row["id"], status=row["status"])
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

    def quarantine(self, incident):
        with closing(self.connect()) as conn, conn:
            cur = conn.execute("INSERT OR IGNORE INTO quarantine SELECT run,device FROM incidents WHERE id=?", (incident,))
            if cur.rowcount:
                conn.execute("INSERT INTO timeline(incident,at,action) VALUES(?,?,?)",
                             (incident, now(), "Simulated quarantine applied"))


def summary(record):
    phrases = {"known": "Supervised score crossed the attack threshold",
               "anomaly": "Isolation Forest crossed the anomaly threshold",
               "review": "Supervised score entered the investigation band"}
    return phrases[record["decision"]] + "."


def export_csv(records):
    fields = ["id", "at", "source", "scenario", "device", "decision", "status", "risk", "attack_score",
              "anomaly_score", "rule_flag", "latency_ms", "mode", "model_profile", "truth", "family"]
    output = StringIO()
    writer = csv.DictWriter(output, fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(records)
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
    add(f"{record['status']} · {record['risk']} risk · {record['at']}")
    add(f"{record['device']} · {record['source']} · {record['scenario']}")
    add(f"Profile {record['model_profile']} · Mode {record['mode']} · Model {record['version']}")
    add(f"Simulated quarantine {'applied' if record['quarantined'] else 'inactive'}")
    content.append(Spacer(1, 12))
    add("Detection evidence", "Heading2")
    add(summary(record))
    add(f"Supervised attack score {record['attack_score']:.3f} (threshold {record['thresholds']['attack']:.3f}).")
    add(f"Isolation Forest score {record['anomaly_score']:.3f} (threshold {record['thresholds']['anomaly']:.3f}).")
    add("Device identities are simulated. Timestamps mark replay, and quarantine is a local simulation.")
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
