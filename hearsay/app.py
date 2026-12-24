"""The comparison page, the clinician screen and the "why" page.

Meant for one person on their own computer. There is no login: a clinician picks their name.
"""
import threading
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import scenario
from .demo import MODES, fill, run
from .gateway import Gateway, IncompleteRecord
from .meko import MekoError, OfflineMeko


class NewRuling(BaseModel):
    clinician: str
    patient: str
    topic: str
    status: str
    read: list[str]         # the evidence that was on the screen


def offline_ward() -> Gateway:
    g = Gateway(OfflineMeko(), "hearsay-ward", "offline-only", {scenario.CLINICIAN})
    fill(g, scenario.WARD)
    return g


def make_app(gateway: Gateway | None = None) -> FastAPI:
    app = FastAPI(title="Hearsay")
    # Only pages opened from this computer may talk to it.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    g, live = gateway or offline_ward(), gateway is not None
    one_at_a_time = threading.Lock()
    reader = min(g.clinicians)

    @app.exception_handler(MekoError)
    @app.exception_handler(IncompleteRecord)
    def meko_failed(_: Request, problem: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(problem)}, 502)

    @app.get("/api/comparison")
    def comparison() -> dict:
        return {"modes": MODES, "runs": {mode: run(mode) for mode in MODES}}

    @app.get("/api/ward")
    def ward() -> dict:
        with one_at_a_time:
            return {**g.ward(reader), "clinicians": sorted(g.clinicians), "live": live}

    @app.get("/api/why")
    def why(patient: str, topic: str) -> dict:
        with one_at_a_time:
            found = g.why(reader, patient, topic)
        if not found["steps"] and not found["evidence"]:
            raise HTTPException(404, f"Nothing is on file about {topic} for {patient}.")
        return {**found, "clinicians": sorted(g.clinicians)}

    @app.post("/api/rulings")
    def rulings(new: NewRuling, x_hearsay: str = Header()) -> dict:
        # The header is there because another website can't send it without permission.
        with one_at_a_time:
            if not g.record(new.patient, new.topic, reader).evidence:
                raise HTTPException(404, f"Nothing is on file about {new.topic} for {new.patient}.")
            try:
                return g.rule(new.clinician, new.patient, new.topic, new.status, date.today().isoformat(), new.read)
            except PermissionError as problem:
                raise HTTPException(403, str(problem)) from None
            except ValueError as problem:
                raise HTTPException(422, str(problem)) from None

    app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
    return app
