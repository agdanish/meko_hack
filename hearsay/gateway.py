"""The only door between the agents and Meko.

Everything the project knows lives in Meko. This process only remembers what it has just
written, because hosted Meko can take a few seconds to show a new memory.
Each record is a readable sentence, then the same facts as signed JSON. It is kept twice:
as a memory, which is what agents search and share, and as a turn in the patient's own
conversation, which is what the certainty rule reads. Meko lists only the 20 newest memories,
but it can page through a conversation and says how many turns there are, so a missing part of
a record is noticed. The signature matters because Meko also writes memories by itself (it
extracts them from saved conversations), and those must not count as claims or rulings.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date as day
from functools import cached_property

from . import access, rules
from .meko import MekoError
from .rules import CONFIRMED, FORMS, POSSIBLE, PROBABLE, RANK, RULED_OUT, UNKNOWN, Evidence, Ruling

RECORD = re.compile(r"^(?P<said>.*) \[hearsay (?P<data>\{.*\}) (?P<sig>[0-9a-f]{32})\]$", re.S)
WORDS = {RULED_OUT: "ruled out", UNKNOWN: "not established", POSSIBLE: "possible", PROBABLE: "probable",
         CONFIRMED: "confirmed"}

KEEPER = "hearsay"      # the agent id that owns each patient's conversation. Only the owner may read one.
PAGE = 100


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
    form: str = ""       # a key of rules.FORMS, if it is one of those


@dataclass
class Record:
    """One patient and topic, as read from Meko just now."""
    evidence: dict[str, Evidence]
    claims: list[dict]
    rulings: list[dict]
    hashes: dict[str, str] = field(default_factory=dict)    # evidence id to the document's full hash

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
    def waiting(self) -> list[Evidence]:
        """What a clinician still has to decide about, if anything."""
        return rules.unsettled(list(self.evidence.values()), self.ruling)

    @property
    def raised(self) -> bool:
        """Someone has said the patient has it, or a document is on file that no agent has reported on.

        A claim with nothing behind it adds nothing to the status, but it isn't the same as silence.
        """
        cited = {i for c in self.claims for i in c["cites"]}
        return any(c["said"] != RULED_OUT for c in self.claims) or any(
            e.strength.supports != UNKNOWN or e.id not in cited for e in self.evidence.values())

    @property
    def bare(self) -> bool:
        """Someone has said the patient has it, and nothing on file supports that."""
        return not self.sources and any(c["said"] != RULED_OUT for c in self.claims)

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
        self._texts: dict[str, str] = {}
        self._name = datapack

    @property
    def version(self) -> int:
        """Goes up each time this gateway writes. Lets an open page notice without asking Meko."""
        return len(self._written)

    # ---- what agents may do -------------------------------------------------

    def file(self, agent: str, doc: Document) -> str:
        """Keep the original document and return its evidence id. The same text is kept once."""
        self._may(agent, doc.patient, doc.topic, "file a document")
        if doc.form and doc.form not in FORMS:
            raise ValueError(f"not a known form of document: {doc.form!r}")
        if not doc.patient.strip() or not doc.text.strip():
            raise ValueError("a document needs a patient and some text")
        chat = self._chat(agent, doc.patient)
        body = f"{doc.title}\n{doc.author}, {doc.date}\n\n{doc.text}\n".encode()
        kept = self._meko.call("artifact_put", filename=f"{doc.patient}-{doc.date}.txt", content_type="text/plain",
                               content_base64=base64.b64encode(body).decode(), conversation_id=chat,
                               agent_id=agent, datapack_id=self._pack)
        key = f"E-{kept['content_hash'][:8]}"
        if key not in self.record(doc.patient, doc.topic, agent).evidence:
            self._write(agent, f"{doc.patient}: {doc.title} by {doc.author}, {doc.date}, is on file as {key}.", {
                "type": "evidence", "id": key, "agent": agent, "patient": doc.patient, "topic": doc.topic, "kind": doc.kind,
                "date": doc.date, "title": doc.title, "form": doc.form, "hash": kept["content_hash"]},
                f"File {doc.title}", "Original documents are kept so that a claim can be checked against them.")
        return key

    def recall(self, agent: str, patient: str, question: str, limit: int = 10, acting: bool = True) -> dict:
        """What Meko says: collective memory first, then what other agents noted.

        Limited to signed records about this patient, and shared lessons. A shared memory leaves
        Meko's memory search and joins its knowledge base, so this searches both.

        An agent with the limited view searches collective memory only, so other agents' claims never
        reach it. Unless a person is only looking, what comes back is saved with the agent's next claim.
        """
        self._may(agent, patient, question, "search the record", "" if acting else " (a person tried this on the Memory page)")
        only = {"force_source": "knowledge_base"} if access.level(agent) == access.LIMITED else {}
        found = self._meko.call("context_search", query=f"{patient} {question}", limit=limit, agent_id=agent,
                                conversation_id=self._chat(agent, patient), datapack_id=self._pack, **only)["results"]
        found = [(m["chunk_text"], True) for m in found["knowledge_base"] or []] + [
            (m["memory"], False) for m in found["memory"] or []]
        mine = [(r, shared) for text, shared in found if (r := self._read(text)) and r["patient"] in (patient, "")]
        if acting:
            seen = self._seen.setdefault((agent, patient), [])
            seen += dict.fromkeys(r["id"] for r, _ in mine if r["id"] not in seen)
        return {"notes": [r["said_as"] for r, _ in mine], "ignored": len(found) - len(mine),
                "found": [{"id": r["id"], "by": self._by(r), "type": r["type"], "topic": r["topic"], "text": r["said_as"],
                           "status": r.get("said", r.get("status")), "seq": r.get("seq", 0), "shared": shared}
                          for r, shared in mine]}

    def propose(self, agent: str, patient: str, topic: str, status: str, cites: list[str], date: str,
                because: str = "", used: tuple[str, ...] = ()) -> dict:
        """Ask for a status. The answer says what the record may actually say, and why.

        `because` is the agent's own reason, and `used` the recalled memories behind it. They are kept so
        that a person can follow the agent's thinking. The rule never looks at them.
        """
        self._may(agent, patient, topic, "make a claim")
        record = self.record(patient, topic, agent)
        cited = [record.evidence[c] for c in dict.fromkeys(cites) if c in record.evidence]
        verdict = rules.judge(status, topic, cited, list(record.evidence.values()), record.ruling)
        # Documents that repeat others, and state it more firmly than the evidence allows.
        lessons = self.lessons(topic)
        overstated = [e.form for e in cited if e.form and not e.strength.refutes and e.strength.supports == UNKNOWN
                      ] if status in (PROBABLE, CONFIRMED) and RANK[status] > RANK.get(verdict.status, 0) else []
        claim = {"type": "claim", "id": f"C-{len(record.claims) + 1}-{agent}-{topic}", "patient": patient, "topic": topic,
                 "agent": agent, "said": status, **asdict(verdict), "cites": [e.id for e in cited],
                 "unknown_cites": [c for c in cites if c not in record.evidence],
                 "had_read": list(self._seen.get((agent, patient), [])), "date": date, "because": because[:300],
                 "used": [i for i in used if i in self._seen.get((agent, patient), [])],
                 "overstated_by": sorted(set(overstated)),
                 "caution": " ".join(r["said_as"] for r in lessons if r["form"] in {e.form for e in cited}),
                 "after_ruling": record.rulings[-1]["seq"] if record.rulings else 0}
        # Another agent's claim may already support more than this one does.
        now = Record(record.evidence, [*record.claims, claim], record.rulings).status
        self._write(agent, f"{patient}: {agent} said {topic} is {WORDS[status]}. "
                           f"The record says {WORDS[now]}. {verdict.reason}", claim,
                    f"Is {topic} {WORDS[status]}?", verdict.reason,
                    [f"Cited {', '.join(claim['cites']) or 'nothing'}",
                     f"Had already read {', '.join(claim['had_read']) or 'nothing'}",
                     *([f"The agent's reason: {claim['because']}"] if because else [])])
        claim["learned"] = self._learn(agent, topic, claim["overstated_by"], lessons) if overstated else []
        return claim

    def caution(self, agent: str, patient: str, topic: str, form: str) -> str:
        """What earlier patients' notes taught us about this sort of document, or nothing."""
        self._agent(agent)
        return " ".join(r["said_as"] for r in self.lessons(topic) if r["form"] == form) if form else ""

    def check_order(self, agent: str, patient: str, topic: str, order: str, emergency: bool = False) -> dict:
        """Does the record support an order that relies on this diagnosis, or on its absence?

        "Ask first" for a drug that treats epilepsy means that epilepsy isn't established. For
        penicillin it means that an allergy hasn't been ruled out, however weak the claim is.

        Never a veto: the prescriber decides. In an emergency it doesn't even ask first.
        """
        self._may(agent, patient, topic, "check a drug order")
        risky, fine = topic in rules.UNSAFE_IF_TRUE, False
        try:
            record = self.record(patient, topic, agent)
            status, review = record.status, record.under_review
            if risky:
                review = bool(record.waiting)
                fine = not review and (status == RULED_OUT or status == UNKNOWN and not record.raised)
            else:
                fine = not review and RANK.get(status, 0) >= RANK[PROBABLE]
            known = f"{topic.capitalize()} is {WORDS[status]} for {patient}"
            if review:
                known += ", but evidence is waiting for a clinician" if risky else (
                    ", but evidence against it is waiting for a clinician")
            elif risky and status == UNKNOWN:
                known = (f"Someone has written {topic} for {patient}, without evidence. That doesn't make it safe"
                         if record.bare else
                         f"A document about {topic} is on file for {patient}, but no agent has drawn a conclusion from it"
                         if record.raised else f"No {topic} is on file for {patient}. That isn't proof there is none")
        except (MekoError, IncompleteRecord) as problem:
            status, review, known = UNKNOWN, False, f"The record couldn't be read ({problem})"
        if emergency and risky and not fine:
            outcome, reason = "go_ahead_emergency", (f"Hearsay doesn't block emergency treatment, but tell the "
                                                     f"prescriber now: {known[:1].lower() + known[1:]}.")
        elif emergency:
            outcome, reason = "go_ahead_emergency", f"Emergency treatment doesn't wait. For review afterwards: {known}."
        elif fine and risky and status == UNKNOWN:
            outcome, reason = "nothing_on_file", f"{known}. Ask the patient, as always."
        elif fine:
            outcome, reason = "supported", f"{known}. The prescriber signs as usual."
        else:
            outcome, reason = "ask_first", f"{known}. Check with the prescriber before giving {order}."
        logged = self._log(agent, patient, f"Order: {order}, for {topic}", outcome, reason)
        return {"outcome": outcome, "status": status, "reason": reason, "logged": logged}

    # ---- what only a clinician may do ---------------------------------------

    def rule(self, clinician: str, patient: str, topic: str, status: str, date: str,
             read: list[str] | None = None) -> dict:
        """Record a clinician's decision and share it with every agent through collective memory.

        Names are checked against a list; this is not a login. Meko can't undo a promotion, so a
        change of mind is a new ruling and the newest one counts.

        `read` is the evidence the clinician was shown. Anything else on file still counts as new
        afterwards. Without it, the ruling covers everything on file.
        """
        if clinician not in self.clinicians:
            raise PermissionError(f"{clinician} is not on the list of clinicians, so can't make a ruling")
        if status not in (RULED_OUT, POSSIBLE, PROBABLE, CONFIRMED):
            raise ValueError(f"not a ruling: {status!r}")
        record = self.record(patient, topic, clinician)
        seq = record.rulings[-1]["seq"] + 1 if record.rulings else 1
        considered = sorted(record.evidence if read is None else record.evidence.keys() & set(read))
        ruling = {"type": "ruling", "id": f"R-{seq}-{topic}", "seq": seq, "patient": patient, "topic": topic,
                  "status": status, "clinician": clinician, "date": date, "considered": considered}
        self._write(clinician, f"{patient}: {clinician} marked {topic} {WORDS[status]} on {date}, having "
                               f"considered {', '.join(ruling['considered']) or 'no documents'}.", ruling,
                    f"Ruling on {topic}", "Only a clinician can confirm this or rule it out.", share=True)
        for wait in (1, 2, 4, 8, 0):        # hosted Meko can take a few seconds to show a new memory
            shared = map(self._read, self._newest_shared(clinician, patient))
            if any(r and r["id"] == ruling["id"] and r["patient"] == patient for r in shared):
                break
            self._sleep(wait)
        else:
            raise MekoError("memory_promote", "not_visible", "The ruling was sent but can't be read back yet.")
        return ruling

    # ---- what people can look up --------------------------------------------

    def ward(self, reader: str) -> dict:
        """Every patient and topic, with what waits for a clinician first, and the lessons so far."""
        rows = self._everyone()
        waiting, settled = [], []
        for patient, topic in dict.fromkeys((r["patient"], r["topic"]) for r in rows if r["patient"] and r["type"] != "refusal"):
            record = self._build(rows, patient, topic)
            item = {"patient": patient, "topic": topic, "status": record.status, "raised": record.raised, "bare": record.bare}
            if not record.waiting:
                settled.append(item)
                continue
            ruling, ids = record.ruling, {e.id for e in record.waiting}
            waiting.append({**item, "ruling": asdict(ruling) if ruling else None, "evidence": [
                {**self._describe(e), "decides": e.id in ids, "text": self.text(reader, patient, topic, e.id, record)}
                for e in record.evidence.values()]})
        return {"waiting": waiting, "settled": settled,
                "lessons": [r["said_as"] for r in rows if r["type"] == "lesson"]}

    def why(self, reader: str, patient: str, topic: str) -> dict:
        """Who first wrote it, who repeated it, what evidence there is, and who ruled on it."""
        record = self.record(patient, topic, reader)
        steps, rulings, started = [], list(record.rulings), False
        known = {r["id"]: {"by": self._by(r), "status": r.get("said", r.get("status"))}
                 for r in [*record.claims, *record.rulings, *self.lessons(topic)]}
        for c in record.claims:
            while rulings and rulings[0]["seq"] <= c["after_ruling"]:
                steps.append({"step": "ruling", **rulings.pop(0)})
            cites = [record.evidence[i] for i in c["cites"] if i in record.evidence]
            original = any(e.strength.supports != UNKNOWN or e.strength.refutes for e in cites)
            # "First" is whoever first said the patient might have it, whatever they based it on.
            first = not started and c["said"] != RULED_OUT
            started = started or first
            steps.append({"step": "first" if first else "evidence" if original else "repeat", "agent": c["agent"],
                          "date": c["date"], "said": c["said"], "outcome": c["outcome"], "reason": c["reason"],
                          "caution": c.get("caution", ""), "cites": [self._describe(e) for e in cites],
                          "because": c.get("because", ""), "used": [known[i] for i in c.get("used", []) if i in known],
                          "had_read": [known[i] for i in c["had_read"] if i in known and known[i]["by"] != c["agent"]]})
        return {"patient": patient, "topic": topic, "status": record.status, "waiting": bool(record.waiting),
                "raised": record.raised, "bare": record.bare,
                "voices": record.voices, "sources": record.sources,
                "steps": steps + [{"step": "ruling", **r} for r in rulings],
                "evidence": [{**self._describe(e), "text": self.text(reader, patient, topic, e.id, record)}
                             for e in record.evidence.values()]}

    def memories(self) -> list[dict]:
        """Every claim, ruling, lesson and refusal: who wrote it, who recalled it before their next claim, and
        whether it is shared with every agent."""
        rows = self._everyone()
        readers: dict[tuple, dict] = {}
        for r in rows:
            for key in r.get("had_read", []):
                for about in (r["patient"], ""):        # a lesson is about no patient
                    readers.setdefault((about, key), {})[r["agent"]] = None
        return [{"type": r["type"], "patient": r["patient"], "topic": r["topic"], "by": self._by(r), "text": r["said_as"],
                 "date": r.get("date", ""), "shared": r["type"] in ("ruling", "lesson"),
                 "recalled_by": [a for a in readers.get((r["patient"], r["id"]), {}) if a != self._by(r)]}
                for r in rows if r["type"] != "evidence"]

    @staticmethod
    def _by(r: dict) -> str:
        return r.get("clinician") or r.get("agent", "")

    def text(self, reader: str, patient: str, topic: str, key: str, record: Record | None = None) -> str:
        """The original document, checked against the hash in its evidence record."""
        record = record or self.record(patient, topic, reader)
        wanted = record.hashes[key]
        if wanted not in self._texts:
            kept = self._meko.call("artifact_get", content_hash=wanted, agent_id=reader, datapack_id=self._pack,
                                   conversation_id=self._chat(reader, patient))
            body = base64.b64decode(kept["content_base64"])
            if hashlib.sha256(body).hexdigest() != wanted:
                raise MekoError("artifact_get", "changed", f"{key} is not the document that was filed")
            self._texts[wanted] = body.decode()
        return self._texts[wanted]

    @staticmethod
    def _describe(e: Evidence) -> dict:
        return {"id": e.id, "title": e.title, "date": e.date, "label": e.strength.label,
                "supports": e.strength.supports, "refutes": e.strength.refutes}

    # ---- lessons shared across patients --------------------------------------

    def _learn(self, agent: str, topic: str, forms: list[str], known: list[dict]) -> list[str]:
        """Once a sort of document has overstated things for two patients, tell every agent.

        The lesson names the sort of document and nothing else: no patient, date or wording.
        """
        learned, new = [], set(forms) - {r["form"] for r in known}
        try:
            rows = self._everyone() if new else []
            for form in new:
                if len({r["patient"] for r in rows if form in r.get("overstated_by", []) and r["topic"] == topic}) < 2:
                    continue
                self._write(agent, f"{FORMS[form].capitalize()} have stated {topic} more firmly than the evidence "
                                   "allowed, for more than one patient. Check the original note.",
                            {"type": "lesson", "id": f"L-{form}-{topic}", "agent": agent, "patient": "", "topic": topic,
                             "form": form},
                            "What have earlier patients taught us?", "Two patients' notes did this.", share=True)
                learned.append(form)
        except (MekoError, IncompleteRecord):
            pass            # The claim itself is saved. The next overstated note tries again.
        return learned

    def _promote(self, agent: str, patient: str, key: str) -> None:
        done = self._meko.call("memory_promote", memory_ids=[key], agent_id=agent, datapack_id=self._pack,
                               conversation_id=self._chat(agent, patient))
        if key not in done.get("inserted_ids", []) + done.get("updated_ids", []):
            raise MekoError("memory_promote", "not_promoted", key)

    # ---- reading and writing Meko -------------------------------------------

    def record(self, patient: str, topic: str, reader: str) -> Record:
        return self._build(self._rows(patient), patient, topic)

    def lessons(self, topic: str) -> list[dict]:
        """What earlier patients taught every agent. Kept in a conversation about no patient."""
        return [r for r in self._rows("") if r["type"] == "lesson" and r["topic"] == topic]

    def _rows(self, patient: str) -> list[dict]:
        """One patient's whole record."""
        return self._signed(self._turns(self._chat(KEEPER, patient)))

    def _everyone(self) -> list[dict]:
        chats = {chat: None for (agent, _), chat in self._chats.items() if agent == KEEPER}
        offset, more = 0, True
        while more:
            got = self._meko.call("conversation_list", agent_id=KEEPER, limit=200, offset=offset, datapack_id=self._pack)
            chats |= {c["id"]: None for c in got["conversations"] if c["agent_id"] == KEEPER}
            offset += len(got["conversations"])
            more = got["has_more"]
            if more and not got["conversations"]:
                raise IncompleteRecord("Meko stopped before the end of its list of conversations")
        return self._signed([text for chat in chats for text in self._turns(chat)])

    def _signed(self, texts: list[str]) -> list[dict]:
        return [r for text in dict.fromkeys(texts + self._written) if (r := self._read(text))]

    @staticmethod
    def _build(rows: list[dict], patient: str, topic: str) -> Record:
        rows = [r for r in rows if r["patient"] == patient and r["topic"] == topic]
        found = [r for r in rows if r["type"] == "evidence"]
        evidence = {r["id"]: Evidence(r["id"], patient, topic, r["kind"], r["date"], r["title"], r.get("form", ""))
                    for r in found}
        return Record(evidence, [r for r in rows if r["type"] == "claim"],
                      sorted((r for r in rows if r["type"] == "ruling"), key=lambda r: r["seq"]),
                      {r["id"]: r["hash"] for r in found})

    def _turns(self, chat: str) -> list[str]:
        """Every record in a conversation, oldest first, or an error. Never a quiet part of it."""
        found: dict[str, str] = {}
        while True:
            got = self._settled("conversation_get", conversation_id=chat, agent_id=KEEPER, include_messages=True,
                                limit=PAGE, offset=len(found), datapack_id=self._pack)
            before, total = len(found), got.get("message_count")
            found |= {m["message_id"]: m["output"] for m in got.get("messages") or []}
            if total is not None and len(found) >= total:
                return list(found.values())
            if len(found) == before:
                raise IncompleteRecord(f"Meko returned {len(found)} of {total or 'an unknown number of'} records")

    def _newest_shared(self, reader: str, patient: str) -> list[str]:
        got = self._meko.call("memory_get_all", conversation_id=self._chat(reader, patient), agent_id=reader,
                              promoted=True, datapack_id=self._pack)
        return [m["data"] for m in got["promoted_memories"]]

    def _write(self, agent: str, said: str, record: dict, asked: str, why: str, plan: list[str] = (),
               share: bool = False) -> None:
        """Save a record as a memory, then in the patient's conversation. It counts once both are done."""
        text = self._signed_text(said, record)
        reply = self._meko.call("memory_add", text=text, agent_id=agent,
                                conversation_id=self._chat(agent, record["patient"]),
                                metadata=json.dumps({"hearsay": record["type"], "patient": record["patient"]}),
                                datapack_id=self._pack)
        if not reply.get("results"):
            raise MekoError("memory_add", "nothing_saved")
        if share:
            self._promote(agent, record["patient"], reply["results"][0]["id"])
        self._keep(record["patient"], f"{agent}: {asked}", text, why, plan)

    def _keep(self, patient: str, asked: str, text: str, why: str, plan: list[str] = ()) -> None:
        self._settled("conversation_add_message", conversation_id=self._chat(KEEPER, patient), input=asked, output=text,
                      reasoning=why, plan=list(plan), agent_id=KEEPER, datapack_id=self._pack)
        self._written.append(text)

    def _signed_text(self, said: str, record: dict) -> str:
        data = json.dumps(record, separators=(",", ":"), sort_keys=True)
        return f"{said} [hearsay {data} {self._sign(said, data)}]"

    def _read(self, text: str) -> dict | None:
        match = RECORD.match(text)
        if not match or not hmac.compare_digest(self._sign(match["said"], match["data"]), match["sig"]):
            return None
        return {**json.loads(match["data"]), "said_as": match["said"]}

    def _sign(self, said: str, data: str) -> str:
        return hmac.new(self._key, f"{said}\n{data}".encode(), hashlib.sha256).hexdigest()[:32]

    def _log(self, agent: str, patient: str, asked: str, answered: str, why: str) -> bool:
        """Save an order check so it shows in Meko's decision traces. False means it wasn't saved."""
        try:
            self._settled("conversation_add_message", conversation_id=self._chat(agent, patient), input=asked,
                          output=answered, reasoning=why, agent_id=agent, datapack_id=self._pack)
            return True
        except MekoError:
            return False

    def _settled(self, tool: str, **arguments) -> dict:
        """Hosted Meko can take a moment to see a new conversation, so "not found" is asked again."""
        for wait in (2, 4, None):
            try:
                return self._meko.call(tool, **arguments)
            except MekoError as problem:
                if problem.code != "not_found" or wait is None:
                    raise
                self._sleep(wait)

    def _chat(self, agent: str, patient: str) -> str:
        if (agent, patient) not in self._chats:
            made = self._meko.call("conversation_create", agent_id=agent, session_id=f"hearsay-{patient or 'all'}-{agent}",
                                   title=f"{agent}: {patient or 'all patients'}", datapack_id=self._pack)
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

    def _may(self, agent: str, patient: str, topic: str, do: str, how: str = "") -> None:
        """Stop an agent that has no business with patients, and write down that it tried."""
        self._agent(agent)
        if access.level(agent) != access.NONE:
            return
        if patient.strip():
            try:        # in the patient's conversation only: other agents have no use for it
                self._keep(patient, f"{agent}: {do}", self._signed_text(
                    f"{patient}: {agent} was refused when it tried to {do}{how}.",
                    {"type": "refusal", "id": f"X-{uuid.uuid4().hex[:8]}", "agent": agent, "patient": patient,
                     "topic": topic, "date": day.today().isoformat()}), access.MEANS[access.NONE])
            except MekoError:
                pass        # refused all the same
        raise PermissionError(f"The {agent} agent isn't allowed to {do}: it has no access to patient records")

    def _agent(self, name: str) -> None:
        if name.strip().casefold() in {c.casefold() for c in self.clinicians}:
            raise PermissionError(f"{name} is a clinician's name, so an agent can't use it")
