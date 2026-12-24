"""What the web pages can ask for. The server and the demo inside a web page both use this."""
from __future__ import annotations

import threading
from datetime import date

from . import fhir, plain, scenario
from .demo import MODES, fill, run
from .gateway import Gateway, IncompleteRecord
from .meko import MekoError, OfflineMeko
from .rules import EVIDENCE


def offline_ward() -> Gateway:
    g = Gateway(OfflineMeko(), "hearsay-ward", "offline-only", {scenario.CLINICIAN})
    fill(g, scenario.WARD)
    return g


class Desk:
    def __init__(self, gateway: Gateway | None = None):
        self.g, self.live = gateway or offline_ward(), gateway is not None
        self.lock = threading.Lock()        # one request at a time, so that two rulings can't collide
        self._reader = min(self.g.clinicians)

    def answer(self, what: str, asked: dict) -> tuple[int, dict]:
        """An HTTP-style status and a JSON-ready answer."""
        try:
            with self.lock:
                if what == "comparison":
                    return 200, {"modes": MODES, "runs": {mode: run(mode) for mode in MODES}}
                if what == "ward":
                    return 200, {**self.g.ward(self._reader), "clinicians": sorted(self.g.clinicians), "live": self.live}
                if what in ("why", "patient", "fhir", "rulings"):
                    return self._about(what, asked, asked.get("patient", ""), asked.get("topic", ""))
            return 404, {"detail": "There is no such page."}
        except PermissionError as problem:
            return 403, {"detail": str(problem)}
        except ValueError as problem:
            return 422, {"detail": str(problem)}
        except (MekoError, IncompleteRecord) as problem:
            return 502, {"detail": str(problem)}

    def _about(self, what: str, asked: dict, patient: str, topic: str) -> tuple[int, dict]:
        record = self.g.record(patient, topic, self._reader)
        if topic not in EVIDENCE or not record.evidence and not record.claims:
            return 404, {"detail": f"Nothing is on file about {topic or 'that'} for {patient or 'that patient'}."}
        if what == "fhir":
            return 200, fhir.bundle(record, patient, topic)
        if what == "patient":
            return 200, plain.page(record, patient, topic)
        if what == "why":
            return 200, {**self.g.why(self._reader, patient, topic), "clinicians": sorted(self.g.clinicians)}
        return 200, self.g.rule(asked["clinician"], patient, topic, asked["status"], date.today().isoformat(), asked["read"])
