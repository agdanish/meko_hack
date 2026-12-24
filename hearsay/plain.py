"""What the record says, in words for the patient. Fixed sentences, no AI."""
from __future__ import annotations

from .gateway import Record
from .rules import CONFIRMED, POSSIBLE, PROBABLE, RULED_OUT, UNKNOWN, UNSAFE_IF_TRUE

NAMES = {"epilepsy": "epilepsy", "penicillin allergy": "a penicillin allergy"}
SAYS = {
    POSSIBLE: ("Someone wondered whether you have {x}.", "Not sure. It was raised as a question, and nothing has settled it."),
    PROBABLE: ("You probably have {x}, but it isn't certain.", "Fairly sure. There is evidence for it, but no final proof."),
    CONFIRMED: ("You have {x}.", "Settled. A clinician looked at the evidence and confirmed it."),
    RULED_OUT: ("You don't have {x}.", "Settled. A clinician looked at the evidence and ruled it out."),
}
KINDS = {
    "impression": "what a doctor or nurse first thought",
    "witness_account": "what someone saw happen",
    "routine_eeg_epileptiform": "a brain-wave test with a pattern often seen in epilepsy",
    "routine_eeg_normal": "a normal brain-wave test, which can't settle it either way",
    "video_eeg_epileptic": "an attack recorded on video and a brain-wave test, which showed a seizure",
    "video_eeg_not_epileptic": "an attack recorded on video and a brain-wave test, which showed no seizure",
    "patient_report": "what you or your family remember",
    "recorded_reaction": "a reaction that was seen and written down at the time",
    "skin_test_positive": "a skin test that reacted to penicillin",
    "skin_test_negative": "a skin test that didn't react, which can't settle it alone",
    "challenge_reaction": "a test dose of penicillin that caused a reaction",
    "challenge_tolerated": "a test dose of penicillin that caused no reaction",
    "side_effect": "a side effect, which isn't an allergy",
    "family_history": "a relative's allergy, which isn't yours",
}


def page(record: Record, patient: str, topic: str) -> dict:
    x, status = NAMES[topic], record.status
    if status != UNKNOWN:
        says, sure = (s.format(x=x) for s in SAYS[status])
    elif record.raised:
        says, sure = (f"Some notes mention {x}, but the evidence isn't on file." if record.bare else
                      f"There is a document about {x} in your record, but nobody has drawn a conclusion from it yet."), (
            "Not known. This doesn't mean that you have it, or that you don't.")
    else:
        says, sure = f"Your record doesn't say that you have {x}.", "Nothing on file shows it either way."
    if record.waiting:
        sure = "Under review. New evidence has arrived and a clinician still has to look at it, so this may change."
    copies = sum(e.kind == "restatement" for e in record.evidence.values())
    ruling = record.ruling
    return {"patient": patient, "topic": topic, "status": status, "says": says, "sure": sure,
            "decided": {"clinician": ruling.clinician, "date": ruling.date} if ruling else None,
            "because": [{"date": e.date, "what": KINDS.get(e.kind, "a document nobody has sorted yet")}
                        for e in record.evidence.values() if e.kind != "restatement"],
            "copies": copies, "ask": _ask(record, topic, x),
            "care": _care(record, topic)}


def _ask(record: Record, topic: str, x: str) -> list[str]:
    if record.waiting:
        return ["Who will look at the new evidence, and when?"]
    if record.status == RULED_OUT:
        return [f"Do my other clinics, my pharmacy and my family know that I don't have {x}?"]
    if record.status == CONFIRMED:
        return ["What does this change about my treatment?"]
    if record.status == UNKNOWN and not record.raised:
        return []
    test = "an allergy test" if topic in UNSAFE_IF_TRUE else "a longer brain-wave test"
    return ["Who first wrote this, and what was it based on?", f"Would {test} help to settle it?"]


def _care(record: Record, topic: str) -> str:
    if topic in UNSAFE_IF_TRUE and (record.waiting or record.status != RULED_OUT):
        return ("Don't take penicillin because of this page. Tell everyone who treats you about any past reaction, "
                "and ask them first.")
    return "Don't start, stop or change a medicine because of this page. Ask the person who prescribed it."
