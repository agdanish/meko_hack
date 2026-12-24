"""What the web pages can ask for. The server and the demo inside a web page both use this."""
from __future__ import annotations

import re
import threading
from datetime import date, timedelta

from . import access, fhir, plain, scenario
from .attack import attack
from .demo import MODES, fill, run
from .gateway import Document, Gateway, IncompleteRecord
from .meko import MekoError, OfflineMeko
from .reader import ReaderDown, UnreadableNote, View, decide, read
from .rules import EVIDENCE, FORMS

CHANGES = ("rulings", "notes", "orders", "recalls")        # what a page can send. Everything else only reads.
PATIENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}")


def offline_ward() -> Gateway:
    g = Gateway(OfflineMeko(), "hearsay-ward", "offline-only", {scenario.CLINICIAN})
    fill(g, scenario.WARD)
    return g


class Desk:
    def __init__(self, gateway: Gateway | None = None, reader=read):
        self.g, self.live, self._read = gateway or offline_ward(), gateway is not None, reader
        self.lock = threading.Lock()        # one request at a time, so that two rulings can't collide
        self._reader = min(self.g.clinicians)

    def answer(self, what: str, asked: dict) -> tuple[int, dict]:
        """An HTTP-style status and a JSON-ready answer."""
        try:
            if what == "changes":
                return 200, {"version": self.g.version}
            if what == "choices":
                return 200, self._choices()
            if what == "notes":         # takes the lock itself, because an AI reader can be slow
                return 200, self._note(**asked)
            with self.lock:
                if what == "orders":
                    return 200, self._order(**asked)
                if what == "recalls":
                    return 200, self._recall(**asked)
                if what == "memories":
                    return 200, {"memories": self.g.memories(), "agents": access.AGENTS, "means": access.MEANS,
                                 "live": self.live}
                if what == "comparison":
                    return 200, {"modes": MODES, "runs": {mode: run(mode) for mode in MODES}}
                if what == "attack":            # on a record of its own, never the one on these pages
                    return 200, attack()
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

    @staticmethod
    def _choices() -> dict:
        """What the forms offer."""
        return {"agents": scenario.AGENTS, "forms": FORMS, "topics": {
            topic: {"kinds": {k: s.label for k, s in kinds.items()}, "drug": scenario.DRUGS[topic],
                    "examples": scenario.EXAMPLES[topic]} for topic, kinds in EVIDENCE.items()}}

    def _note(self, agent: str, patient: str, topic: str, kind: str, form: str, title: str, author: str,
              written_on: str, text: str) -> dict:
        """Hand a note to an agent, which files it, reads it and proposes a status."""
        self._check(patient, topic)
        title, author, text = " ".join(title.split()), " ".join(author.split()), text.strip()
        if agent not in scenario.AGENTS or kind not in EVIDENCE[topic]:
            raise ValueError("Choose the agent and the kind of evidence from the lists.")
        if not title or not author or not text:
            raise ValueError("A note needs a title, an author and some text.")
        if len(title) > 100 or len(author) > 100 or len(text) > 20_000:
            raise ValueError("That is too long. Titles and authors can have 100 characters, and notes 20,000.")
        if date.fromisoformat(written_on) > date.today() + timedelta(days=1):       # the browser may be a time zone ahead
            raise ValueError("A note can't be from the future.")
        with self.lock:
            recalled = self.g.recall(agent, patient, topic)["found"]
            key = self.g.file(agent, Document(patient, topic, kind, written_on, title, author, text, form))
            caution = self.g.caution(agent, patient, topic, form)
            before = [c["said"] for c in self.g.record(patient, topic, agent).claims if c["agent"] == agent]
        out = {"evidence_id": key, "recalled": recalled, "said": None, "outcome": "filed", "missing": [], "caution": "",
               "because": "", "used": [], "reason": "The note names no diagnosis, so it was filed and nothing was claimed."}
        try:
            view = decide(self._read, agent, text, topic, caution, recalled, before[-1] if before else None)
        except (ReaderDown, UnreadableNote) as problem:
            view, out["reason"] = View(None), f"The note was filed, but it couldn't be read. {problem}"
        with self.lock:
            if view.said:
                claim = self.g.propose(agent, patient, topic, view.said, [key], date.today().isoformat(), view.because, view.used)
                out |= {k: claim[k] for k in ("said", "outcome", "reason", "missing", "caution", "because")}
                out["used"] = [m for m in recalled if m["id"] in claim["used"]]
            record = self.g.record(patient, topic, agent)
        return {**out, "status": record.status, "waiting": bool(record.waiting)}

    def _order(self, patient: str, topic: str, drug: str, emergency: bool) -> dict:
        self._check(patient, topic)
        drug = " ".join(drug.split())
        if not 0 < len(drug) <= 100:
            raise ValueError("Name the drug, in 100 characters or fewer.")
        return self.g.check_order("pharmacy", patient, topic, drug, emergency)

    def _recall(self, agent: str, patient: str, topic: str) -> dict:
        """What an agent would find in Meko now. A person is asking, so it doesn't count as the agent's reading."""
        self._check(patient, topic)
        if agent not in access.AGENTS:
            raise ValueError("Choose the agent from the list.")
        view = {"access": access.level(agent), "refused": ""}
        try:
            return {**view, **self.g.recall(agent, patient, topic, acting=False)}
        except PermissionError as problem:
            return {**view, "refused": f"{problem}. This try was written to the patient's record.", "found": [], "ignored": 0}

    @staticmethod
    def _check(patient: str, topic: str) -> None:
        if not PATIENT.fullmatch(patient):
            raise ValueError("A patient number has up to 40 letters, digits, dots, dashes or underscores, such as P-101.")
        if topic not in EVIDENCE:
            raise ValueError(f"Hearsay has no evidence rules for {topic or 'that'}.")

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
