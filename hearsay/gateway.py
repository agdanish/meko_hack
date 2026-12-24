"""The only door between the agents and Meko.

Everything the project knows lives in Meko. This process only remembers what it has just
written, because hosted Meko can take a few seconds to show a new memory.
Each record is one memory: a readable sentence, then the same facts as signed JSON.
The signature matters because Meko also writes memories by itself (it extracts them
from saved conversations), and those must not count as claims or rulings.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
from dataclasses import asdict, dataclass
from functools import cached_property

from . import rules
from .meko import MekoError
from .rules import CONFIRMED, POSSIBLE, PROBABLE, RANK, RULED_OUT, UNKNOWN, Evidence, Ruling

RECORD = re.compile(r"^(?P<said>.*) \[hearsay (?P<data>\{.*\}) (?P<sig>[0-9a-f]{32})\]$", re.S)
WORDS = {RULED_OUT: "ruled out", UNKNOWN: "not established", POSSIBLE: "possible", PROBABLE: "probable",
         CONFIRMED: "confirmed"}


class IncompleteRecord(RuntimeError):
    """Meko returned only part of the patient's record, so no status can be trusted."""


@dataclass(frozen=True)
class Document:
    patient: str
    topic: str
    kind: str           # a key of rules.EVIDENCE[topic]
    date: str
    title: str
    author: str
    text: str


@dataclass
class Record:
    """One patient and topic, as read from Meko just now."""
    evidence: dict[str, Evidence]
    claims: list[dict]
    rulings: list[dict]

    @property
    def ruling(self) -> Ruling | None:
        if not self.rulings:
            return None
        last = self.rulings[-1]
        return Ruling(last["status"], last["clinician"], last["date"], tuple(last["considered"]))

    @property
    def status(self) -> str:
        """The latest ruling, or the strongest status accepted since."""
        after = self.rulings[-1]["seq"] if self.rulings else 0
        found = [c["status"] for c in self.claims if c["after_ruling"] == after]
        if self.ruling and self.ruling.status in (RULED_OUT, CONFIRMED):
            return self.ruling.status
        if self.ruling:
            found.append(self.ruling.status)
        return max(found, key=RANK.__getitem__, default=UNKNOWN)

    @property
    def under_review(self) -> bool:
        """Evidence against the diagnosis is on file and no clinician has ruled on it yet."""
        settled = self.ruling.considered if self.ruling else ()
        return self.status != RULED_OUT and any(
            e.strength.refutes and e.id not in settled for e in self.evidence.values())

    @property
    def voices(self) -> int:
        """Agents who said it was at least probable, whatever they based it on."""
        return len({c["agent"] for c in self.claims if RANK.get(c["said"], 0) >= RANK[PROBABLE]})

    @property
    def sources(self) -> int:
        """Original pieces of evidence for it. Documents that repeat others count as none."""
        return sum(e.strength.supports != UNKNOWN for e in self.evidence.values())


class Gateway:
    def __init__(self, meko, datapack: str, signing_key: str, clinicians: set[str], sleep=time.sleep):
        if not signing_key:
            raise ValueError("a signing key is needed")
        self._meko, self._key, self._sleep = meko, signing_key.encode(), sleep
        self.clinicians = frozenset(clinicians)
        self._chats: dict[tuple[str, str], str] = {}
        self._seen: dict[tuple[str, str], list[str]] = {}
        self._written: list[str] = []
        self._name = datapack

    # ---- what agents may do -------------------------------------------------

    def file(self, agent: str, doc: Document) -> str:
        """Keep the original document and return its evidence id. The same text is kept once."""
        self._agent(agent)
        chat = self._chat(agent, doc.patient)
        body = f"{doc.title}\n{doc.author}, {doc.date}\n\n{doc.text}\n".encode()
        kept = self._meko.call("artifact_put", filename=f"{doc.patient}-{doc.date}.txt", content_type="text/plain",
                               content_base64=base64.b64encode(body).decode(), conversation_id=chat,
                               agent_id=agent, datapack_id=self._pack)
        key = f"E-{kept['content_hash'][:8]}"
        if key not in self.record(doc.patient, doc.topic, agent).evidence:
            self._write(agent, f"{doc.patient}: {doc.title} by {doc.author}, {doc.date}, is on file as {key}.", {
                "type": "evidence", "id": key, "patient": doc.patient, "topic": doc.topic, "kind": doc.kind,
                "date": doc.date, "title": doc.title, "hash": kept["content_hash"]})
        return key

    def recall(self, agent: str, patient: str, question: str, limit: int = 10) -> dict:
        """What shared memory says, limited to signed records about this patient."""
        self._agent(agent)
        found = self._meko.call("memory_search", query=f"{patient} {question}", limit=limit, agent_id=agent,
                                conversation_id=self._chat(agent, patient), datapack_id=self._pack)["results"]
        records = [r for m in found if (r := self._read(m["memory"]))]
        mine = [r for r in records if r["patient"] == patient]
        seen = self._seen.setdefault((agent, patient), [])
        seen += [r["id"] for r in mine if r["id"] not in seen]
        return {"notes": [r["said_as"] for r in mine], "ignored": len(found) - len(mine)}

    def propose(self, agent: str, patient: str, topic: str, status: str, cites: list[str], date: str) -> dict:
        """Ask for a status. The answer says what the record may actually say, and why."""
        self._agent(agent)
        record = self.record(patient, topic, agent)
        cited = [record.evidence[c] for c in dict.fromkeys(cites) if c in record.evidence]
        verdict = rules.judge(status, topic, cited, list(record.evidence.values()), record.ruling)
        claim = {"type": "claim", "id": f"C-{len(record.claims) + 1}-{agent}", "patient": patient, "topic": topic,
                 "agent": agent, "said": status, **asdict(verdict), "cites": [e.id for e in cited],
                 "unknown_cites": [c for c in cites if c not in record.evidence],
                 "had_read": list(self._seen.get((agent, patient), [])), "date": date,
                 "after_ruling": record.rulings[-1]["seq"] if record.rulings else 0}
        # Another agent's claim may already support more than this one does.
        now = Record(record.evidence, [*record.claims, claim], record.rulings).status
        self._write(agent, f"{patient}: {agent} said {topic} is {WORDS[status]}. "
                           f"The record says {WORDS[now]}. {verdict.reason}", claim)
        claim["logged"] = self._log(agent, patient, f"Is {topic} {WORDS[status]}?",
                                    f"{verdict.outcome}: {WORDS[now]}", verdict.reason,
                                    [f"Cited {', '.join(claim['cites']) or 'nothing'}",
                                     f"Had already read {', '.join(claim['had_read']) or 'nothing'}"])
        return claim

    def check_order(self, agent: str, patient: str, topic: str, order: str, emergency: bool = False) -> dict:
        """Does the record support an order that relies on this diagnosis?

        Never a veto: the prescriber decides. In an emergency it doesn't even ask first.
        """
        self._agent(agent)
        try:
            record = self.record(patient, topic, agent)
            status, review = record.status, record.under_review
            known = f"{topic.capitalize()} is {WORDS[status]} for {patient}"
            if review:
                known += ", but evidence against it is waiting for a clinician"
        except (MekoError, IncompleteRecord) as problem:
            status, review, known = UNKNOWN, False, f"The record couldn't be read ({problem})"
        if emergency:
            outcome, reason = "go_ahead_emergency", f"Emergency treatment doesn't wait. For review afterwards: {known}."
        elif RANK.get(status, 0) >= RANK[PROBABLE] and not review:
            outcome, reason = "supported", f"{known}. The prescriber signs as usual."
        else:
            outcome, reason = "ask_first", f"{known}. Check with the prescriber before giving {order}."
        logged = self._log(agent, patient, f"Order: {order}, for {topic}", outcome, reason, [])
        return {"outcome": outcome, "status": status, "reason": reason, "logged": logged}

    # ---- what only a clinician may do ---------------------------------------

    def rule(self, clinician: str, patient: str, topic: str, status: str, date: str) -> dict:
        """Record a clinician's decision and share it with every agent through collective memory.

        Names are checked against a list; this is not a login. Meko can't undo a promotion, so a
        change of mind is a new ruling and the newest one counts.
        """
        if clinician not in self.clinicians:
            raise PermissionError(f"{clinician} is not on the list of clinicians, so can't make a ruling")
        if status not in (RULED_OUT, POSSIBLE, PROBABLE, CONFIRMED):
            raise ValueError(f"not a ruling: {status!r}")
        record = self.record(patient, topic, clinician)
        seq = record.rulings[-1]["seq"] + 1 if record.rulings else 1
        ruling = {"type": "ruling", "id": f"R-{seq}-{topic}", "seq": seq, "patient": patient, "topic": topic,
                  "status": status, "clinician": clinician, "date": date, "considered": sorted(record.evidence)}
        key = self._write(clinician, f"{patient}: {clinician} marked {topic} {WORDS[status]} on {date}, having "
                                     f"considered {', '.join(ruling['considered']) or 'no documents'}.", ruling)
        done = self._meko.call("memory_promote", memory_ids=[key], agent_id=clinician, datapack_id=self._pack,
                               conversation_id=self._chat(clinician, patient))
        if key not in done.get("inserted_ids", []) + done.get("updated_ids", []):
            raise MekoError("memory_promote", "not_promoted", key)
        for wait in (1, 2, 4, 8, 0):        # hosted Meko can take a few seconds to show a new memory
            shared = map(self._read, self._pages(self._chat(clinician, patient), clinician, shared=True))
            if any(r and r["id"] == ruling["id"] and r["patient"] == patient for r in shared):
                break
            self._sleep(wait)
        else:
            raise MekoError("memory_promote", "not_visible", "The ruling was sent but can't be read back yet.")
        ruling["logged"] = self._log(clinician, patient, f"Ruling on {topic}", WORDS[status],
                                     f"Considered {', '.join(ruling['considered']) or 'no documents'}", [])
        return ruling

    # ---- reading and writing Meko -------------------------------------------

    def record(self, patient: str, topic: str, reader: str) -> Record:
        chat = self._chat(reader, patient)
        texts = self._pages(chat, reader, shared=False) + self._pages(chat, reader, shared=True)
        rows = [r for text in dict.fromkeys(texts + self._written)
                if (r := self._read(text)) and r["patient"] == patient and r["topic"] == topic]
        evidence = {r["id"]: Evidence(r["id"], patient, topic, r["kind"], r["date"], r["title"])
                    for r in rows if r["type"] == "evidence"}
        return Record(evidence, [r for r in rows if r["type"] == "claim"],
                      sorted((r for r in rows if r["type"] == "ruling"), key=lambda r: r["seq"]))

    def _pages(self, chat: str, reader: str, shared: bool) -> list[str]:
        """Every memory in the datapack, oldest first, or an error. Never a quiet part of it."""
        found: dict[str, str] = {}
        page = 1
        while True:
            got = self._meko.call("memory_get_all", conversation_id=chat, agent_id=reader, promoted=shared,
                                  datapack_id=self._pack, page=page, page_size=100)
            for m in got.get("promoted_memories" if shared else "memories", []):
                found.setdefault(m["id"], m["data"])
            # A Meko without paging answers page 1 again and again.
            if page >= got.get("total_pages", 1) or got.get("page", page) != page:
                break
            page += 1
        if len(found) < got.get("total", 0):
            raise IncompleteRecord(f"Meko listed {len(found)} of {got['total']} memories")
        return list(found.values())[::-1]

    def _write(self, agent: str, said: str, record: dict) -> str:
        data = json.dumps(record, separators=(",", ":"), sort_keys=True)
        text = f"{said} [hearsay {data} {self._sign(said, data)}]"
        reply = self._meko.call("memory_add", text=text, agent_id=agent,
                                conversation_id=self._chat(agent, record["patient"]),
                                metadata=json.dumps({"hearsay": record["type"], "patient": record["patient"]}),
                                datapack_id=self._pack)
        if not reply.get("results"):
            raise MekoError("memory_add", "nothing_saved")
        self._written.append(text)
        return reply["results"][0]["id"]

    def _read(self, text: str) -> dict | None:
        match = RECORD.match(text)
        if not match or not hmac.compare_digest(self._sign(match["said"], match["data"]), match["sig"]):
            return None
        return {**json.loads(match["data"]), "said_as": match["said"]}

    def _sign(self, said: str, data: str) -> str:
        return hmac.new(self._key, f"{said}\n{data}".encode(), hashlib.sha256).hexdigest()[:32]

    def _log(self, agent: str, patient: str, asked: str, answered: str, why: str, plan: list[str]) -> bool:
        """Save the turn so it shows in Meko's decision traces. False means it wasn't saved."""
        for wait in (2, 4, 0):
            try:
                self._meko.call("conversation_add_message", conversation_id=self._chat(agent, patient), input=asked,
                                output=answered, reasoning=why, plan=plan, agent_id=agent, datapack_id=self._pack)
                return True
            except MekoError as problem:
                if problem.code != "not_found":     # hosted Meko can take a moment to see a new conversation
                    return False
                self._sleep(wait)
        return False

    def _chat(self, agent: str, patient: str) -> str:
        if (agent, patient) not in self._chats:
            made = self._meko.call("conversation_create", agent_id=agent, session_id=f"hearsay-{patient}-{agent}",
                                   title=f"{agent}: {patient}", datapack_id=self._pack)
            self._chats[agent, patient] = made["id"]
        return self._chats[agent, patient]

    @cached_property
    def _pack(self) -> str:
        """Opened on first use, so that an order can still be checked when Meko is down."""
        return self._open(self._name)

    def _open(self, name: str) -> str:
        trace = hashlib.sha256(name.encode()).hexdigest()[:32]
        found = self._meko.call("datapack_search", name=name, conversation_id=trace)["datapacks"]
        for d in found:
            if name in (d.get("name"), d.get("datapack_name")):
                return d.get("datapack_id") or d["id"]
        return self._meko.call("datapack_create", name=name, conversation_id=trace)["datapack_id"]

    def _agent(self, name: str) -> None:
        if name in self.clinicians:
            raise PermissionError(f"{name} is a clinician's name, so an agent can't use it")
