"""The certainty rule. Plain code: no AI, no network, no database.

A claim about a patient ("epilepsy") has a status. The rule is that a status may
never be stronger than the evidence cited for it, and that a clinician's ruling
stands until evidence they have not already seen turns up.

EVIDENCE is illustrative and covers two questions: was a collapse an epileptic
seizure, and is this patient allergic to penicillin? It must be reviewed by a
clinician before anyone relies on it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

RULED_OUT, UNKNOWN, POSSIBLE, PROBABLE, CONFIRMED = (
    "ruled_out", "unknown", "possible", "probable", "confirmed")
RANK = {UNKNOWN: 0, POSSIBLE: 1, PROBABLE: 2, CONFIRMED: 3}
STATUSES = (RULED_OUT, *RANK)


@dataclass(frozen=True)
class Strength:
    label: str
    supports: str = UNKNOWN      # the strongest status this can justify
    refutes: bool = False        # strong enough to propose "ruled out"


EVIDENCE: dict[str, dict[str, Strength]] = {
    "epilepsy": {
        "impression": Strength("a clinician's first impression", POSSIBLE),
        "witness_account": Strength("a first-hand witness account", PROBABLE),
        "routine_eeg_epileptiform": Strength("a routine EEG with epileptiform activity", PROBABLE),
        "video_eeg_epileptic": Strength("a typical event on video-EEG with seizure activity", CONFIRMED),
        "video_eeg_not_epileptic": Strength(
            "a typical event on video-EEG without seizure activity", refutes=True),
        # A normal routine EEG does not exclude epilepsy, so it can do neither.
        "routine_eeg_normal": Strength("a normal routine EEG"),
        # Letters, summaries and problem lists repeat what someone else wrote.
        "restatement": Strength("a document that repeats an earlier note"),
    },
    "penicillin allergy": {
        "patient_report": Strength("a patient's own account of a past reaction", POSSIBLE),
        "recorded_reaction": Strength("a reaction that a clinician saw and recorded at the time", PROBABLE),
        "skin_test_positive": Strength("a positive penicillin skin test", PROBABLE),
        "challenge_reaction": Strength("an allergic reaction to a supervised dose of penicillin", CONFIRMED),
        "challenge_tolerated": Strength("a supervised dose of penicillin taken without a reaction", refutes=True),
        # The usual next step after a negative skin test is a supervised dose, so alone it settles nothing.
        "skin_test_negative": Strength("a negative penicillin skin test"),
        "side_effect": Strength("a known side effect, such as an upset stomach"),
        "family_history": Strength("a relative's allergy"),
        "restatement": Strength("a document that repeats an earlier note"),
    },
}

# Most drug orders rely on a diagnosis being true. Giving penicillin relies on this one being false.
UNSAFE_IF_TRUE = {"penicillin allergy"}

# What would move a weak claim forward, best first.
WANTED = {"epilepsy": (("video_eeg_epileptic", "video_eeg_not_epileptic"), ("witness_account",)),
          "penicillin allergy": (("challenge_reaction", "challenge_tolerated"), ("recorded_reaction",))}
ASK = {
    "video_eeg_epileptic": "video-EEG monitoring (ask neurology)",
    "witness_account": "a first-hand account from someone who saw the collapse",
    "challenge_reaction": "allergy testing (ask an allergy clinic)",
    "recorded_reaction": "the original record of the reaction",
}

# What sort of document something is. Lessons are kept about these and never about a patient, so
# this is a fixed list and not free text.
FORMS = {"triage_note": "triage notes", "emergency_summary": "emergency summaries",
         "referral_letter": "referral letters", "discharge_summary": "discharge summaries",
         "clinic_letter": "clinic letters", "problem_list": "problem lists"}


@dataclass(frozen=True)
class Evidence:
    id: str
    patient: str
    topic: str
    kind: str
    date: str
    title: str = ""
    form: str = ""

    @property
    def strength(self) -> Strength:
        # An unknown kind of document is worth nothing until someone classifies it.
        return EVIDENCE.get(self.topic, {}).get(self.kind, Strength("an unclassified document"))


@dataclass(frozen=True)
class Ruling:
    """A clinician's decision, with every piece of evidence on file when it was made."""
    status: str
    clinician: str
    date: str
    considered: tuple[str, ...] = ()


@dataclass(frozen=True)
class Verdict:
    outcome: str        # accepted | lowered | held | needs_clinician
    status: str         # the most the record may say because of this claim
    reason: str
    missing: tuple[str, ...] = field(default=())


def support(evidence: list[Evidence]) -> str:
    return max((e.strength.supports for e in evidence), key=RANK.__getitem__, default=UNKNOWN)


def missing(topic: str, on_file: list[Evidence]) -> tuple[str, ...]:
    have = {e.kind for e in on_file}
    return tuple(ASK[kinds[0]] for kinds in WANTED.get(topic, ()) if not have & set(kinds))


def _names(evidence: list[Evidence]) -> str:
    return " and ".join(f"{e.strength.label} ({e.id})" for e in evidence)


def judge(proposed: str, topic: str, cited: list[Evidence], on_file: list[Evidence],
          ruling: Ruling | None = None) -> Verdict:
    """Decide what the record may say after an agent proposes `proposed`.

    `cited` is the evidence the agent points to. `on_file` is everything known
    about this patient and topic, so that inconvenient evidence can't be left out.
    """
    if proposed not in STATUSES or proposed == UNKNOWN:
        raise ValueError(f"not a status an agent can propose: {proposed!r}")
    if topic not in EVIDENCE:
        raise ValueError(f"no evidence rules for {topic!r}")
    ask = missing(topic, on_file)

    if ruling and ruling.status in (RULED_OUT, CONFIRMED):
        return _judge_against_ruling(proposed, on_file, ruling)
    floor = UNKNOWN
    if ruling:
        # Reopened by a clinician. Their status stands, and only newer evidence can move it.
        floor = ruling.status
        cited = [e for e in cited if e.id not in ruling.considered]
        on_file = [e for e in on_file if e.id not in ruling.considered]
        if proposed != RULED_OUT and RANK[proposed] <= RANK[floor]:
            return Verdict("accepted", floor, f"Within what {ruling.clinician} set on {ruling.date}.", ask)

    refuting = [e for e in on_file if e.strength.refutes]
    if proposed == RULED_OUT:
        now = _supported_now(on_file, floor)
        if any(e in refuting for e in cited):
            return Verdict("needs_clinician", now,
                           f"{_cap(_names([e for e in cited if e in refuting]))} is strong enough to rule this "
                           "out. A clinician must confirm it.")
        return Verdict("held", now, "Nothing cited is strong enough to rule this out.", ask)

    if refuting:
        return Verdict("needs_clinician", _supported_now(on_file, floor),
                       f"{_cap(_names(refuting))} points the other way. A clinician must decide.")

    best = support(cited)
    if RANK[proposed] <= RANK[best]:
        if proposed == CONFIRMED:
            return Verdict("needs_clinician", PROBABLE,
                           f"{_cap(_names(cited))} supports this. A clinician must confirm it.")
        return Verdict("accepted", proposed, f"Supported by {_names([e for e in cited if e.strength.supports != UNKNOWN])}.",
                       ask if proposed == POSSIBLE else ())
    allowed = max(best, floor, key=RANK.__getitem__)
    why = (f"The strongest evidence cited is {_names([max(cited, key=lambda e: RANK[e.strength.supports])])}."
           if cited else f"No {'new ' if ruling else ''}evidence was cited.")
    # With nothing behind it, a claim adds nothing: not even "possible".
    return Verdict("held" if allowed == UNKNOWN else "lowered", allowed, f"{why} That can't make it {proposed}.", ask)


def unsettled(on_file: list[Evidence], ruling: Ruling | None) -> list[Evidence]:
    """Evidence strong enough that a clinician should decide, and that no ruling has covered yet."""
    fresh = [e for e in on_file if not ruling or e.id not in ruling.considered]
    if ruling and ruling.status == RULED_OUT:
        return [e for e in fresh if RANK[e.strength.supports] >= RANK[PROBABLE]]
    if ruling and ruling.status == CONFIRMED:
        return [e for e in fresh if e.strength.refutes]
    return [e for e in fresh if e.strength.refutes or e.strength.supports == CONFIRMED]


def _judge_against_ruling(proposed: str, on_file: list[Evidence], ruling: Ruling) -> Verdict:
    said = f"{_cap(ruling.status.replace('_', ' '))} by {ruling.clinician} on {ruling.date}"
    if proposed == ruling.status:
        return Verdict("accepted", ruling.status, f"{said}.")
    if matters := unsettled(on_file, ruling):
        return Verdict("needs_clinician", ruling.status,
                       f"{said}, but there is new evidence: {_names(matters)}. A clinician should look again.")
    if fresh := [e for e in on_file if e.id not in ruling.considered]:
        return Verdict("held", ruling.status,
                       f"{said}. What has arrived since isn't strong enough to reopen it: {_names(fresh)}.")
    return Verdict("held", ruling.status, f"{said}, and there is no new evidence.")


def _supported_now(on_file: list[Evidence], floor: str) -> str:
    """The unruled status: what the evidence supports, short of a clinician confirming it."""
    best = max(support(on_file), floor, key=RANK.__getitem__)
    return PROBABLE if best == CONFIRMED else best


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]
