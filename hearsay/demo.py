"""The same patient, notes and agents, under three ways of handling memory.

hearsay  shared memory through the gateway
votes    shared memory where a claim stands once two agents say it, and the majority wins
alone    the gateway's rule, but each agent has a Meko datapack of its own
"""
from __future__ import annotations

import uuid
from collections import Counter

from . import scenario as s
from .gateway import WORDS, Gateway
from .meko import OfflineMeko
from .reader import read
from .rules import CONFIRMED, PROBABLE, RANK, RULED_OUT, UNKNOWN

MODES = {"hearsay": "Hearsay", "votes": "Two agents agree", "alone": "No shared memory"}


class Votes:
    """The baseline. An agent's newest statement replaces its older one, so it can change its mind."""

    def __init__(self, meko):
        self._meko, self._agents = meko, {}
        self._pack = meko.call("datapack_create", name="votes", conversation_id=uuid.uuid4().hex)["datapack_id"]

    def say(self, agent: str, status: str, text: str) -> None:
        chat = self._meko.call("conversation_create", agent_id=agent, session_id=agent, datapack_id=self._pack)["id"]
        self._agents[agent] = chat
        self._meko.call("memory_add", text=f"{status}|{text}", agent_id=agent, conversation_id=chat,
                        datapack_id=self._pack)

    def status(self) -> tuple[str, str]:
        if not self._agents:
            return UNKNOWN, "Nobody has said anything."
        rows = self._meko.call("memory_get_all", conversation_id=next(iter(self._agents.values())), page_size=100,
                               datapack_id=self._pack)["memories"]
        newest: dict[str, str] = {}
        for m in rows:                                          # newest first
            newest.setdefault(m["agent_id"], m["data"].split("|")[0])
        sides = Counter("yes" if RANK.get(v, 0) >= RANK[PROBABLE] else v for v in newest.values())
        side, count = max(sides.items(), key=lambda x: x[1])
        tally = ", ".join(f"{n} for {'epilepsy' if k == 'yes' else WORDS[k]}" for k, n in sides.items())
        if count < 2 or list(sides.values()).count(count) > 1:
            return "possible", f"No agreement yet: {tally}."
        return (CONFIRMED if side == "yes" else side), f"The majority wins: {tally}."


def run(mode: str, meko=None, key: str = "demo-only", pack: str = "hearsay-demo") -> list[dict]:
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    if meko and mode != "hearsay":
        raise ValueError("only the hearsay mode runs on hosted Meko")
    return _run_votes() if mode == "votes" else _run_gateway(mode == "hearsay", meko, key, pack)


def _run_votes() -> list[dict]:
    votes, out = Votes(OfflineMeko()), []
    for agent, date, docs in s.STEPS:
        said = read(docs[-1].text) if docs else RULED_OUT
        if said:
            votes.say(agent, said, docs[-1].text if docs else "Clinician's ruling")
        status, why = votes.status()
        out.append(_step(agent, date, docs, said, status, why))
    status, why = votes.status()
    fine = RANK.get(status, 0) >= RANK[PROBABLE]
    out.append(_order("supported" if fine else "ask_first", status,
                      f"{why} {'Nothing stops the order.' if fine else 'Check with the prescriber first.'}"))
    return out


def _run_gateway(shared: bool, meko, key: str, pack: str) -> list[dict]:
    gates: dict[str, Gateway] = {}
    common = meko or OfflineMeko()

    def gate(who: str) -> Gateway:
        name = "all" if shared else who
        if name not in gates:
            gates[name] = Gateway(common, pack if shared else f"{pack}-{who}", key, {s.CLINICIAN})
        return gates[name]

    out, earlier = [], {}
    for agent, date, docs in s.STEPS:
        # Alone, the clinician's ruling reaches the neurology agent they work with and nobody else.
        g = gate("neurology" if agent == s.CLINICIAN else agent)
        if agent == s.CLINICIAN:
            ruling = g.rule(agent, s.PATIENT, s.TOPIC, RULED_OUT, date)
            out.append(_step(agent, date, docs, RULED_OUT, ruling["status"],
                             "Ruled out after reading everything on file."
                             + (" Every agent can now see this." if shared else " Only neurology's memory has this."),
                             outcome="ruling"))
            continue
        memory = g.recall(agent, s.PATIENT, s.TOPIC)
        cites = [g.file(agent, d) for d in docs]
        # A document that names no diagnosis is new evidence for what the agent already thought.
        said = earlier[agent] = read(docs[-1].text) or earlier[agent]
        claim = g.propose(agent, s.PATIENT, s.TOPIC, said, cites, date)
        now = g.record(s.PATIENT, s.TOPIC, agent)
        out.append(_step(agent, date, docs, said, now.status, claim["reason"], outcome=claim["outcome"],
                         missing=list(claim["missing"]), voices=now.voices, sources=now.sources,
                         recalled=len(memory["notes"]), review=now.under_review))
    check = gate("pharmacy").check_order("pharmacy", s.PATIENT, s.TOPIC, s.ORDER)
    out.append(_order(check["outcome"], check["status"], check["reason"]))
    return out


def _step(agent, date, docs, said, status, why, **more) -> dict:
    return {"agent": agent, "date": date, "document": docs[-1].title if docs else "Clinician's ruling",
            "text": docs[-1].text if docs else "", "said": said, "status": status, "why": why,
            "outcome": "said" if said else "filed only", **more}


def _order(outcome, status, why) -> dict:
    return {"agent": "pharmacy", "date": s.STEPS[-1][1], "document": f"Order for {s.ORDER}", "text": "",
            "said": None, "status": status, "why": why, "outcome": outcome, "order": True}
