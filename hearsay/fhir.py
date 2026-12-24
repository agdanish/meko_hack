"""Export one patient's record on one topic as FHIR R4, the format many hospital systems exchange.

FHIR has fewer steps than Hearsay, so `verificationStatus.text` keeps Hearsay's own word. A claim
that nobody has backed is exported as "unconfirmed" and not left out: a missing allergy reads as none.
"""
from __future__ import annotations

import uuid

from .gateway import WORDS, Record
from .rules import CONFIRMED, POSSIBLE, PROBABLE, RULED_OUT, UNKNOWN

CONDITION = {UNKNOWN: "unconfirmed", POSSIBLE: "unconfirmed", PROBABLE: "provisional", CONFIRMED: "confirmed",
             RULED_OUT: "refuted"}
ALLERGY = {**CONDITION, PROBABLE: "unconfirmed"}          # FHIR allergies have no "provisional"
CODES = {"epilepsy": ("84757009", "Epilepsy"), "penicillin allergy": ("91936005", "Allergy to penicillin")}
TERMS = "http://terminology.hl7.org/CodeSystem/"


def bundle(record: Record, patient: str, topic: str) -> dict:
    who = {"identifier": {"system": "urn:hearsay:patient", "value": patient}}
    main = _url(patient, topic)
    entries = []
    said = record.raised or record.status != UNKNOWN
    if said:
        entries.append({"fullUrl": main, "resource": _claim(record, patient, topic, who)})
    for e in record.evidence.values():
        document = {
            "resourceType": "DocumentReference", "status": "current", "subject": who,
            "identifier": [{"system": "urn:hearsay:sha256", "value": record.hashes[e.id]}],
            "type": {"text": e.strength.label}, "description": e.title,
            "content": [{"attachment": {"contentType": "text/plain", "title": e.title, "creation": e.date}}]}
        if said:
            document["context"] = {"related": [{"reference": main}]}
        entries.append({"fullUrl": _url(patient, topic, e.id), "resource": document})
    return {"resourceType": "Bundle", "type": "collection", "entry": entries}


def _claim(record: Record, patient: str, topic: str, who: dict) -> dict:
    allergy, status, ruling = topic == "penicillin allergy", record.status, record.ruling
    system, code = ("allergyintolerance", ALLERGY[status]) if allergy else ("condition", CONDITION[status])
    number, name = CODES[topic]
    notes = [f"Hearsay's status: {WORDS[status]}."]
    if ruling:
        notes.append(f"Marked {WORDS[ruling.status]} by {ruling.clinician} on {ruling.date}.")
    if record.waiting:
        notes.append("Evidence is waiting for a clinician's decision.")
    if status == UNKNOWN:
        notes.append("It has been written down, but no original evidence is on file." if record.bare else
                     "A document about it is on file, but no conclusion has been drawn from it.")
    out = {
        "resourceType": "AllergyIntolerance" if allergy else "Condition",
        "verificationStatus": {"coding": [{"system": f"{TERMS}{system}-{'verification' if allergy else 'ver-status'}",
                                           "code": code}], "text": WORDS[status]},
        "code": {"coding": [{"system": "http://snomed.info/sct", "code": number, "display": name}], "text": topic},
        "patient" if allergy else "subject": who,
        "note": [{"text": " ".join(notes)}]}
    if allergy:         # FHIR requires this for allergies. Hearsay doesn't track whether a condition is active.
        out["clinicalStatus"] = {"coding": [{"system": f"{TERMS}allergyintolerance-clinical",
                                             "code": "inactive" if status == RULED_OUT else "active"}]}
    elif record.evidence:
        out["evidence"] = [{"detail": [{"reference": _url(patient, topic, i)} for i in record.evidence]}]
    if ruling:
        out["asserter"] = {"display": ruling.clinician}
        out["recordedDate"] = ruling.date
    return out


def _url(*parts: str) -> str:
    return f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, 'hearsay/' + '/'.join(parts))}"
