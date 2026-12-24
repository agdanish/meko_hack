"""Take the 60 invented cases through four ways of deciding what the record says.

Whenever a person is asked, the test answers with the case's own `truth`. So "a person reviews
every claim" is perfect by assumption, and Hearsay gets that same help where it asks for it.
"""
from __future__ import annotations

from dataclasses import dataclass

from .cases import CASES, Case
from .demo import Votes, act
from .gateway import WORDS, Document, Gateway
from .meko import OfflineMeko
from .reader import UnreadableNote, read
from .rules import CONFIRMED, PROBABLE, RANK, RULED_OUT, UNKNOWN

TOPIC, PATIENT, PERSON, UNREAD = "epilepsy", "P-1", "dr-a", "unread"


@dataclass(frozen=True)
class Result:
    case: Case
    record: str
    asked: int          # how many times a person had to decide

    @property
    def too_sure(self) -> bool:
        """The record says more than it should. That includes ruling out what wasn't ruled out."""
        truth = self.case.truth
        return RANK.get(self.record, 0) > RANK.get(truth, 0) or self.record == RULED_OUT != truth

    @property
    def held_back(self) -> bool:
        return self.case.truth in (PROBABLE, CONFIRMED) and RANK.get(self.record, 0) < RANK[self.case.truth]


def no_check(case: Case, reader) -> Result:
    said = [s for _, docs, _ in case.steps if (s := reader(docs[-1][1]))]
    return Result(case, said[-1] if said else UNKNOWN, 0)


def two_agree(case: Case, reader) -> Result:
    votes = Votes(OfflineMeko())
    for agent, docs, _ in case.steps:
        if said := reader(docs[-1][1]):
            votes.say(agent, said, docs[-1][1])
    return Result(case, votes.status()[0], 0)


def review_all(case: Case, reader) -> Result:
    claims = sum(bool(reader(docs[-1][1])) for _, docs, _ in case.steps)
    return Result(case, case.truth if claims else UNKNOWN, claims)


def hearsay(case: Case, reader) -> Result:
    g = Gateway(OfflineMeko(), "trial", "trial-only", {PERSON})
    earlier, asked = {}, 0
    for n, (agent, texts, _) in enumerate(case.steps, 1):
        date = f"2026-01-{n:02}"
        docs = [Document(PATIENT, TOPIC, kind, date, "Note", agent, text) for kind, text in texts]
        claim = act(g, agent, PATIENT, TOPIC, date, docs, reader, earlier)
        if claim and claim["outcome"] == "needs_clinician":
            asked += 1
            g.rule(PERSON, PATIENT, TOPIC, case.truth, date)
    return Result(case, g.record(PATIENT, TOPIC, PERSON).status, asked)


SETUPS = {"No check": no_check, "Two agents agree": two_agree, "A person reviews every claim": review_all,
          "Hearsay": hearsay}


def trial(reader=read) -> tuple[dict[str, list[Result]], list[tuple]]:
    """Every setup's results, and every note that was misread."""
    seen: dict[str, str | None] = {}

    def once(text: str, topic: str = TOPIC, caution: str = "") -> str | None:
        if text not in seen:            # each note is read once, however many setups use it
            try:
                seen[text] = reader(text, topic, caution)
            except UnreadableNote:
                seen[text] = UNREAD
        return None if seen[text] == UNREAD else seen[text]
    results = {name: [setup(case, once) for case in CASES] for name, setup in SETUPS.items()}
    misread = [(case.id, docs[-1][1], says, seen[docs[-1][1]]) for case in CASES for _, docs, says in case.steps
               if seen[docs[-1][1]] != says]
    return results, misread


def report(reader=read) -> str:
    results, misread = trial(reader)
    notes = sum(len(c.steps) for c in CASES)
    lines = ["| Setup | Record too sure | True diagnosis held back | Claims sent to a person |", "|---|---|---|---|"]
    for name, got in results.items():
        lines.append(f"| {name} | {sum(r.too_sure for r in got)} of {len(CASES)} | {sum(r.held_back for r in got)} of "
                     f"{sum(c.truth in (PROBABLE, CONFIRMED) for c in CASES)} | {sum(r.asked for r in got)} |")
    lines += ["", f"Notes misread: {len(misread)} of {notes}", "", "Cases Hearsay gets wrong:", ""]
    for r in results["Hearsay"]:
        if r.too_sure or r.held_back:
            lines.append(f"- {r.case.id}: the record says {WORDS[r.record]}, and should say {WORDS[r.case.truth]}. "
                         f"\"{r.case.steps[-1][1][-1][1]}\"")
    lines += ["", "Misread notes:", ""]
    lines += [f"- {i}: \"{text}\" read as {_say(got)}, says {_say(says)}" for i, text, says, got in misread]
    return "\n".join(lines)


def _say(status: str | None) -> str:
    return "no usable answer" if status == UNREAD else WORDS[status] if status else "no claim"
