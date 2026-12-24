"""The gateway as an MCP server, so that any team's agents can use the certainty check.

There is deliberately no tool for a ruling: only a person on the Decisions page can make one.
"""
from __future__ import annotations

from datetime import date
from functools import wraps
from typing import Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import access
from .desk import Desk
from .gateway import Document, IncompleteRecord
from .meko import MekoError
from .rules import EVIDENCE, FORMS

Topic = Literal["epilepsy", "penicillin allergy"]
HOW = """Hearsay keeps a shared patient record honest about certainty. Before you write that a patient has or doesn't \
have something: recall what is known, file the document you are working from, then propose a status and cite its \
evidence id. Use the status you get back, not the one you asked for. If the outcome is needs_clinician, a person must \
decide on the Decisions page. Always give the same agent name, and your real one: what you may see \
depends on it. File each document as the kind it really is: a letter, summary or list that repeats what someone else wrote is a "restatement"."""


def make_plugin(desk: Desk) -> MCPServer:
    server, g = MCPServer("hearsay", instructions=HOW), desk.g

    def tool(fn):
        @wraps(fn)
        def safely(*args, **kwargs):
            try:
                with desk.lock:
                    return fn(*args, **kwargs)
            except (ValueError, PermissionError, MekoError, IncompleteRecord) as problem:
                raise ToolError(str(problem)) from None
        return server.tool()(safely)

    @tool
    def evidence_kinds(topic: Topic) -> dict:
        """The kinds of document Hearsay knows for a topic, and the strongest status each one supports."""
        return {"kinds": {k: {"means": s.label, "supports": s.supports, "can_rule_out": s.refutes}
                          for k, s in EVIDENCE[topic].items()}, "forms": FORMS}

    @tool
    def recall(agent: str, patient: str, topic: Topic) -> dict:
        """What the shared record says about a patient, and the notes behind it. Call this first."""
        notes, record = g.recall(agent, patient, topic)["notes"], g.record(patient, topic, agent)
        return {"status": record.status, "waiting_for_a_clinician": bool(record.waiting), "notes": notes,
                "you_may_see": access.MEANS[access.level(agent)],
                "evidence": [g._describe(e) for e in record.evidence.values()
                             if access.level(agent) == access.FULL],
                "lessons": [r["said_as"] for r in g.lessons(topic)]}

    @tool
    def file_document(agent: str, patient: str, topic: Topic, kind: str, title: str, author: str, text: str,
                      written_on: date, form: str = "") -> dict:
        """Keep an original document and get its evidence id. `kind` and `form` come from evidence_kinds."""
        if kind not in EVIDENCE[topic]:
            raise ValueError(f"{kind!r} is not a kind of evidence about {topic}. Use one of: {', '.join(EVIDENCE[topic])}")
        return {"evidence_id": g.file(agent, Document(patient, topic, kind, written_on.isoformat(), title, author, text, form))}

    @tool
    def propose(agent: str, patient: str, topic: Topic, status: Literal["possible", "probable", "confirmed", "ruled_out"],
                evidence_ids: list[str]) -> dict:
        """Ask to record a status. The answer says what the record may say, and why."""
        claim = g.propose(agent, patient, topic, status, evidence_ids, date.today().isoformat())
        return {"outcome": claim["outcome"], "record_says": g.record(patient, topic, agent).status,
                **{k: claim[k] for k in ("reason", "missing", "caution", "unknown_cites")}}

    @tool
    def check_order(agent: str, patient: str, topic: Topic, drug: str, emergency: bool = False) -> dict:
        """Check a drug order against the record. Use the topic the order depends on: "penicillin allergy" before
        giving a penicillin, "epilepsy" before giving a drug for epilepsy. It never forbids an order."""
        return g.check_order(agent, patient, topic, drug, emergency)

    return server
