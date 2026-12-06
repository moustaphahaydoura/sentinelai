"""Local SentinelAI console. It processes bundled benchmark feature rows."""
import asyncio
from collections import Counter
from contextlib import asynccontextmanager, suppress
import json
import logging
import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocketDisconnect

from app.store import STEPS, Store, export_csv, export_pdf, now, summary
from src.sentinel import Engine, RELEASE, RESULTS, ROOT


DEVICES = (
    {"id": "gateway", "name": "Campus Gateway", "role": "Perimeter", "x": 280, "y": 45},
    {"id": "library", "name": "Library Lab", "role": "Student access", "x": 25, "y": 205},
    {"id": "research", "name": "Research Lab", "role": "Lab subnet", "x": 280, "y": 205},
    {"id": "admin", "name": "Admin Office", "role": "Staff subnet", "x": 535, "y": 205},
    {"id": "dns", "name": "DNS Services", "role": "Core services", "x": 280, "y": 370},
)
CLIENTS = ("library", "research", "admin", "dns")
Mode = Literal["maximum", "balanced", "low"]
Status = Literal["Open", "Acknowledged", "Investigating", "Resolved"]
log = logging.getLogger(__name__)


class ReplayCommand(BaseModel):
    action: Literal["start", "pause", "resume", "stop", "reset", "configure"]
    scenario: str | None = Field(default=None, max_length=40)
    speed: float | None = Field(default=None, ge=.25, le=8)
    mode: Mode | None = None


class StatusChange(BaseModel):
    status: Literal["Acknowledged", "Investigating", "Resolved"]


class Quarantine(BaseModel):
    confirmed: Literal[True]


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=360)
    incident: int | None = Field(default=None, gt=0)


class Replay:
    def __init__(self, store, engine, scenarios):
        self.store, self.engine, self.scenarios = store, engine, scenarios
        self.mode, self.speed, self.scenario = "balanced", 1.0, "normal"
        self.task = None
        self.lock = asyncio.Lock()
        self.ready = asyncio.Event()
        self.new_run()

    def new_run(self):
        self.run = uuid4().hex
        self.status = "idle"
        self.error = None
        self.index = 0
        self.events = []
        self.counts = Counter()
        self.device_counts = {device["id"]: Counter() for device in DEVICES}
        self.compare = {name: Counter() for name in ("rule", "hybrid")}
        self.latency = 0.0
        self.last_truth = None
        self.revealed = False

    async def halt(self):
        if self.task is not None:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
            self.task = None

    async def command(self, command):
        async with self.lock:
            if command.scenario is not None and command.scenario not in self.scenarios:
                raise HTTPException(422, "Unknown replay scenario")
            if command.scenario is not None and command.action != "start":
                raise HTTPException(422, "Change scenarios by starting a replay")
            if command.mode is not None:
                self.mode = command.mode
            if command.speed is not None:
                self.speed = command.speed
            match command.action:
                case "start":
                    await self.halt()
                    self.new_run()
                    self.scenario = command.scenario or self.scenario
                    self.status = "running"
                    self.ready.set()
                    self.task = asyncio.create_task(self.play())
                case "pause":
                    if self.status == "running":
                        self.status = "paused"
                        self.ready.clear()
                case "resume":
                    if self.status == "paused":
                        self.status = "running"
                        self.ready.set()
                case "stop":
                    await self.halt()
                    self.status = "stopped"
                case "reset":
                    await self.halt()
                    self.scenario = "normal"
                    self.mode, self.speed = "balanced", 1.0
                    self.new_run()
            return self.state()

    async def play(self):
        scenario = self.scenarios[self.scenario]
        rows = scenario["rows"]
        try:
            while self.index < len(rows):
                await self.ready.wait()
                row = rows[self.index]
                result = await asyncio.to_thread(self.engine.predict, row, self.mode, scenario["profile"])
                if self.status == "paused":
                    continue
                self.accept(row, scenario, result)
                self.index += 1
                if self.index < len(rows):
                    await asyncio.sleep(.80 / self.speed)
            self.status = "finished"
        except Exception:
            log.exception("Benchmark replay failed")
            self.error = "Replay failed while scoring a flow. See the server log for diagnostics."
            self.status = "error"

    def accept(self, row, scenario, result):
        device = CLIENTS[self.index % len(CLIENTS)]
        kind = result["decision"]
        truth = int(row["label"])
        event = {
            **result, "run": self.run, "at": now(), "device": device,
            "source": "UNSW-NB15 benchmark replay", "scenario": scenario["name"],
            "model_profile": scenario["profile"], "version": self.engine.manifest["version"],
            "truth": truth, "family": row["attack_cat"], "challenge": bool(scenario.get("challenge")),
            "risk": {"known": "High", "anomaly": "Elevated", "review": "Review", "normal": "Low"}[kind],
            "features": {key: row[key] for key in ("proto", "service", "state", "dur", "spkts", "dpkts", "sbytes", "dbytes", "sttl", "dttl")},
            "raw_features": {key: value for key, value in row.items() if key not in {"label", "attack_cat"}},
            "explanation": None,
        }
        incident = self.store.record(event) if kind != "normal" else None
        self.counts[kind] += 1
        self.device_counts[device][kind] += 1
        self.device_counts["gateway"][kind] += 1
        self.latency += result["latency_ms"]
        for name, alert in (("rule", result["rule_flag"]), ("hybrid", kind in {"known", "anomaly"})):
            bucket = ("tp" if truth else "fp") if alert else ("fn" if truth else "tn")
            self.compare[name][bucket] += 1
        self.last_truth = {"label": truth, "family": row["attack_cat"], "decision": kind, "incident": incident}
        self.events.append({"time": event["at"], "index": self.index + 1, "device": device,
                            "normal": self.counts["normal"],
                            "alert": self.counts["known"] + self.counts["anomaly"] + self.counts["review"],
                            "anomaly": self.counts["anomaly"], "decision": kind, "incident": incident})

    def state(self):
        selected = self.scenarios[self.scenario]
        quarantines = self.store.quarantines(self.run)
        active = self.store.active(self.run)
        flows = sum(self.counts.values())
        devices = [{**device, **{"flows": sum(self.device_counts[device["id"]].values()),
                                 "alerts": sum(n for k, n in self.device_counts[device["id"]].items() if k != "normal"),
                                 "high": self.device_counts[device["id"]]["known"],
                                 "quarantined": device["id"] in quarantines}} for device in DEVICES]
        return {
            "run": self.run, "status": self.status, "error": self.error,
            "scenario": self.scenario, "profile": selected["profile"],
            "note": selected.get("note"), "mode": self.mode, "speed": self.speed,
            "total": len(selected["rows"]), "flows": flows, "anomalies": self.counts["anomaly"],
            "suspicious": flows - self.counts["normal"], "active_incidents": active,
            "active_devices": sum(device["flows"] > 0 for device in devices),
            "latency_ms": self.latency / flows if flows else None, "devices": devices,
            "chart": self.events[-60:],
            "recent": [{field: record[field] for field in ("id", "at", "device", "decision", "risk", "status", "attack_score")}
                       for record in self.store.list(run=self.run, limit=8)],
            "comparison": None if selected.get("challenge") and not self.revealed else self.compare,
            "challenge": bool(selected.get("challenge")), "truth": self.last_truth if self.revealed else None,
            "thresholds": self.engine.bundles[selected["profile"]]["modes"][self.mode],
        }


def allowed_origin(origin, host):
    if origin is None:
        return True
    url = urlsplit(origin)
    return url.scheme in {"http", "https"} and url.netloc.casefold() == host.casefold()


def create_app(db=None):
    @asynccontextmanager
    async def lifespan(api):
        engine = await asyncio.to_thread(Engine)
        scenarios = json.loads((RELEASE / "replay.json").read_text(encoding="utf-8"))
        api.state.results = json.loads((RESULTS / "evaluation.json").read_text(encoding="utf-8"))
        api.state.store = Store(db or Path(os.getenv("SENTINEL_DB", ROOT / "runtime" / "history.sqlite3")))
        api.state.replay = Replay(api.state.store, engine, scenarios)
        api.state.explanation_lock = asyncio.Lock()
        yield
        await api.state.replay.halt()

    api = FastAPI(title="SentinelAI", lifespan=lifespan, docs_url=None, redoc_url=None)
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver", "::1"])

    @api.middleware("http")
    async def same_origin(request: Request, call_next):
        if request.method not in {"GET", "HEAD"} and not allowed_origin(request.headers.get("origin"), request.headers.get("host", "")):
            return Response(status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def incident_or_404(incident_id):
        record = api.state.store.get(incident_id)
        if record is None:
            raise HTTPException(404, "Incident was not found")
        return {**record, "summary": summary(record), "steps": STEPS}

    async def explained_incident(incident_id):
        record = incident_or_404(incident_id)
        if record["explanation"] is not None:
            return record
        async with api.state.explanation_lock:
            record = incident_or_404(incident_id)
            if record["explanation"] is None:
                raw = api.state.store.model_features(incident_id)
                if raw is not None and record["version"] == api.state.replay.engine.manifest["version"]:
                    explanation = await asyncio.to_thread(api.state.replay.engine.explain, raw, record["model_profile"])
                    api.state.store.cache_explanation(incident_id, explanation)
            return incident_or_404(incident_id)

    @api.get("/api/state")
    async def state():
        return api.state.replay.state()

    @api.get("/api/scenarios")
    def scenarios():
        return {key: {name: value for name, value in info.items() if name != "rows"}
                for key, info in api.state.replay.scenarios.items()}

    @api.get("/api/evaluation")
    def evaluation():
        return api.state.results

    @api.get("/api/research")
    def research():
        from app.research import load_research

        return load_research()

    @api.post("/api/replay")
    async def replay(command: ReplayCommand):
        return await api.state.replay.command(command)

    @api.post("/api/reveal")
    async def reveal():
        current = api.state.replay
        if not (current.scenarios[current.scenario].get("challenge") and current.last_truth):
            raise HTTPException(409, "Complete a jury challenge first")
        current.revealed = True
        return current.state()

    @api.websocket("/api/stream")
    async def stream(socket: WebSocket):
        if not allowed_origin(socket.headers.get("origin"), socket.headers.get("host", "")):
            await socket.close(code=1008)
            return
        await socket.accept()
        payload = None
        try:
            while True:
                state = api.state.replay.state()
                if state != payload:
                    await socket.send_json(state)
                    payload = state
                try:
                    await asyncio.wait_for(socket.receive_text(), timeout=.35)
                except asyncio.TimeoutError:
                    pass
        except (WebSocketDisconnect, RuntimeError):
            return

    @api.get("/api/incidents")
    def incidents(status: Status | None = None, q: str = Query("", max_length=80),
                  limit: int = Query(80, ge=1, le=150), offset: int = Query(0, ge=0)):
        return api.state.store.list(status=status, query=q, limit=limit, offset=offset)

    @api.get("/api/incidents.csv")
    def csv_report(status: Status | None = None, q: str = Query("", max_length=80)):
        records = api.state.store.list(status=status, query=q, limit=-1)
        return Response(export_csv(records), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="sentinel-incidents.csv"'})

    @api.get("/api/incidents/{incident_id}")
    async def incident(incident_id: int):
        return await explained_incident(incident_id)

    @api.patch("/api/incidents/{incident_id}")
    def advance(incident_id: int, change: StatusChange):
        incident_or_404(incident_id)
        if not api.state.store.advance(incident_id, change.status):
            raise HTTPException(409, "Incident status changed or the requested transition is invalid")
        return incident_or_404(incident_id)

    @api.post("/api/incidents/{incident_id}/quarantine")
    def quarantine(incident_id: int, request: Quarantine):
        incident_or_404(incident_id)
        api.state.store.quarantine(incident_id)
        return incident_or_404(incident_id)

    @api.get("/api/incidents/{incident_id}/report.pdf")
    async def pdf_report(incident_id: int):
        record = await explained_incident(incident_id)
        return Response(export_pdf(record), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="sentinel-SA-{incident_id:05d}.pdf"'})

    @api.post("/api/assistant")
    async def assistant(query: Question):
        question = query.question.casefold()
        current = api.state.replay.state()
        record = await explained_incident(query.incident) if query.incident else None
        if "false alarm" in question or "rule" in question:
            results = api.state.results
            original = results["original"]["test"]
            text = (f"On the official test set, the team's TTL rule flagged {original['rule']['fpr']:.1%} of normal flows. "
                    f"The saved Random Forest flagged {original['forest']['fpr']:.1%}. The rule uses source TTL alone. "
                    "The forest combines multiple features. This comparison is specific to UNSW-NB15.")
            evidence = "Official test baseline evaluation"
        elif "difference" in question or "how" in question and "anomaly" in question:
            text = ("Random Forest learns from labeled normal and attack flows. Isolation Forest learns only from normal flows "
                    "and assigns higher scores to unusual records. The console uses separate thresholds and reports unusual flow evidence for investigation.")
            evidence = "Detection methodology"
        elif "device" in question and ("most" in question or "activity" in question):
            devices = sorted((dev for dev in current["devices"] if dev["id"] != "gateway"), key=lambda dev: dev["alerts"], reverse=True)
            text = "No simulated endpoint has generated a suspicious flow in this run."
            if devices[0]["alerts"]:
                highest = [dev["name"] for dev in devices if dev["alerts"] == devices[0]["alerts"]]
                text = f"{', '.join(highest)} recorded the highest suspicious-flow count, at {devices[0]['alerts']} each."
            evidence = "Current run · simulated campus devices"
        elif "recent" in question or "network" in question and "happened" in question:
            text = (f"In the current run, SentinelAI analyzed {current['flows']} flows, including "
                    f"{current['suspicious']} suspicious flows and {current['anomalies']} anomaly-only decisions. "
                    f"There are {current['active_incidents']} active incidents.")
            evidence = "Current replay run"
        elif "steps" in question or "respond" in question:
            text = " ".join(STEPS)
            evidence = "Local defensive investigation checklist"
        elif record and any(word in question for word in ("flag", "feature", "prediction", "explain", "why", "score")):
            text = (f"{summary(record)} The supervised score was {record['attack_score']:.3f} and the "
                    f"anomaly score was {record['anomaly_score']:.3f}.")
            explanation = record.get("explanation")
            if explanation:
                if record["decision"] == "anomaly" and explanation["normal_comparison"]:
                    item = explanation["normal_comparison"][0]
                    text += (f" In normal training traffic, {item['label']} ranged from {item['p05']:.3g} to "
                             f"{item['p95']:.3g} for the middle 90% of flows. This flow measured {item['value']:.3g}.")
                else:
                    contributions = explanation["shap"][:2]
                    text += " The largest TreeSHAP effects on the supervised score were " + ", ".join(
                        f"{item['label']} ({item['effect']:+.3f})" for item in contributions) + "."
            evidence = f"Stored incident SA-{record['id']:05d}"
        else:
            text = "Ask about recent traffic, detector differences, false alarms, or defensive steps. Open an incident for a prediction explanation."
            evidence = "SentinelAI assistant"
        return {"answer": text, "evidence": evidence}

    dist = ROOT / "frontend" / "dist"
    if dist.is_dir():
        api.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @api.get("/")
    def index():
        if not (dist / "index.html").is_file():
            return Response("Build the frontend from frontend/ using npm run build.", status_code=503)
        return FileResponse(dist / "index.html")

    return api


app = create_app()
