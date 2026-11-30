"""Generate the two-page print reference from the release metrics."""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit


HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE.parent / "reports/sentinel-v1/evaluation.json").read_text(encoding="utf-8"))
PDF = Canvas(str(HERE / "SentinelAI-Defense-Cheat-Sheet.pdf"), pagesize=A4)
WIDTH, HEIGHT = A4
INK = colors.HexColor("#172738")
MUTED = colors.HexColor("#43566D")
TEAL = colors.HexColor("#00796F")
MARGIN = 43
PDF.setTitle("SentinelAI Defense Cheat Sheet")


def begin(title, page):
    PDF.setFillColor(colors.HexColor("#102439"))
    PDF.rect(0, HEIGHT - 133, WIDTH, 133, fill=1, stroke=0)
    PDF.setFillColor(colors.HexColor("#63E7D6"))
    PDF.setFont("Helvetica-Bold", 10)
    PDF.drawString(MARGIN, HEIGHT - 43, "SENTINELAI  /  DEFENSE REFERENCE")
    PDF.setFillColor(colors.white)
    PDF.setFont("Helvetica-Bold", 29)
    PDF.drawString(MARGIN, HEIGHT - 90, title)
    PDF.setFillColor(MUTED)
    PDF.setFont("Helvetica", 9)
    PDF.drawString(MARGIN, 28, "UNSW-NB15 benchmark replay")
    PDF.drawRightString(WIDTH - MARGIN, 28, f"{page} / 2")
    return HEIGHT - 163


def block(y, title, detail):
    PDF.setFillColor(TEAL)
    PDF.setFont("Helvetica-Bold", 12.5)
    PDF.drawString(MARGIN, y, title)
    PDF.setFillColor(INK)
    PDF.setFont("Helvetica", 10.5)
    y -= 17
    for line in simpleSplit(detail, "Helvetica", 10.5, WIDTH - 2 * MARGIN):
        PDF.drawString(MARGIN, y, line)
        y -= 14
    return y - 11


def pct(x):
    return f"{x:.2%}"


y = begin("Evidence to defend", 1)
old = DATA["original"]["test"]
strict = DATA["strict"]["modes"]["low"]["hybrid"]
fuzzers = next(family for family in DATA["held_out"] if family["family"] == "Fuzzers")
for title, detail in (
    ("Project summary", "SentinelAI detects and explains suspicious UNSW-NB15 flows using Random Forest, Isolation Forest and an offline incident console."),
    ("Official test baselines", f"On 82,332 flows, the TTL rule had {pct(old['rule']['fpr'])} false positives among normals and {pct(old['rule']['recall'])} recall. The reference Random Forest had {pct(old['forest']['fpr'])} FPR and {pct(old['forest']['recall'])} recall."),
    ("Feature overlap", "A random split left 1,617 validation inputs also present in training. Group on cleaned inputs without targets. The strict test removes 8,542 official test rows that match the full training partition."),
    ("Why the forest", "Grouped validation F1 was 0.9402 for Random Forest and 0.9385 for XGBoost. XGBoost had lower batch latency and a slightly lower FPR. Random Forest had the highest observed F1."),
    ("Operating threshold", f"Balanced full-profile cutoffs are 0.500 for attack and 0.618 for novelty. Strict Low false alarms had {pct(strict['fpr'])} FPR and {pct(strict['recall'])} recall."),
    ("Unfamiliar family", f"5,801 held-out Fuzzers. Supervised recall {pct(fuzzers['supervised']['recall'])}, hybrid recall {pct(fuzzers['hybrid']['recall'])}. Added {fuzzers['rescued']} detections and {fuzzers['extra_false_alarms']} false alerts."),
    ("Metric formulas", "Recall = TP / (TP + FN). FPR = FP / (FP + TN). Precision = TP / (TP + FP). F1 is the harmonic mean of precision and recall."),
    ("One limitation to emphasize", "At low attack prevalence, normal traffic dominates the alert workload. Treat the benchmark as a reproducible lab result and validate locally before operational use."),
):
    y = block(y, title, detail)
assert y > 45
PDF.showPage()

y = begin("Live demo quick reference", 2)
for title, detail in (
    ("Preflight", "Launch locally and open 127.0.0.1:8000. Reset replay and confirm Balanced. Keep PowerPoint and one backup incident PDF open."),
    ("1  Normal operation", "Demo mode > Normal operation. Point to live counters and the synthetic campus map. A labeled normal batch can include false alerts."),
    ("2  Known attack", "Demo mode > Known attack. Wait for a red incident. Point to the supervised threshold and the distinct novelty score."),
    ("3  AI investigation", "Open the incident, read a positive and a negative SHAP contribution, then ask why the flow was flagged. Reference intervals describe anomaly context separately."),
    ("4  Unfamiliar traffic", "Demo mode > Unfamiliar traffic. The Fuzzers-excluded model produces an amber result for these selected examples. State the measured gain and the additional false alerts."),
    ("5  Compare the detectors", "Demo mode > Rule versus hybrid. Compare correct detections, false alarms and misses on the same records. Use AI Laboratory for full benchmark counts."),
    ("6  Response and export", "Acknowledge an incident from the current run, start investigation, simulate quarantine, and inspect the network map. Download its PDF."),
    ("Jury challenge", "Ask a jury member to choose Normal, Known or Unfamiliar. Predict first and reveal the dataset ground truth afterward."),
    ("If replay stalls", "Wait briefly on the first uncached explanation. Reload the page if the stream disconnects. Reports & History retains incidents across a reset or restart. Return to saved evidence if needed."),
):
    y = block(y, title, detail)
assert y > 45
PDF.showPage()
PDF.save()
