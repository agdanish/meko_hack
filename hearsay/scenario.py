"""Synthetic patients. Every person, place and note here is invented."""
from .gateway import Document

PATIENT, TOPIC, CLINICIAN = "P-014", "epilepsy", "dr-menon"


def _doc(kind, date, title, author, text, form="", patient=PATIENT, topic=TOPIC):
    return Document(patient, topic, kind, date, title, author, text, form)


TRIAGE = _doc("impression", "2026-03-02", "Triage note", "Triage doctor",
              "34-year-old collapsed at work. A colleague mentioned some brief jerking. Possible seizure?", "triage_note")
ED_SUMMARY = _doc("restatement", "2026-03-02", "Emergency summary", "Emergency department",
                  "Seizure. Discharged home. Referred to neurology.", "emergency_summary")
REFERRAL = _doc("restatement", "2026-03-09", "Referral letter", "GP surgery",
                "Thank you for seeing this patient with epilepsy.", "referral_letter")
WITNESS = _doc("witness_account", "2026-03-20", "Witness account", "Colleague, by phone",
               "She went pale, slumped, then both arms jerked for about ten seconds. Awake within a minute.")
VIDEO_EEG = _doc("video_eeg_not_epileptic", "2026-04-14", "Video-EEG report", "Neurophysiology",
                 "A typical event was recorded with no seizure activity. These events are not epileptic.")
OLD_PACKET = _doc("restatement", "2026-09-30", "Transferred problem list", "Previous clinic",
                  "Epilepsy. See enclosed witness account.", "problem_list")

# (who acts, date, what they are handed). The last document is the one they act on.
STEPS = [
    ("intake", "2026-03-02", [TRIAGE]),
    ("emergency", "2026-03-02", [ED_SUMMARY]),
    ("neurology", "2026-03-09", [REFERRAL]),
    ("neurology", "2026-03-20", [WITNESS]),
    ("neurology", "2026-04-14", [VIDEO_EEG]),
    (CLINICIAN, "2026-04-14", []),
    ("discharge", "2026-09-30", [WITNESS, OLD_PACKET]),
    ("pharmacy", "2026-09-30", [WITNESS, OLD_PACKET]),
]
ORDER = "levetiracetam"


# What the pages offer: which agent a note can go to, the usual drug for each question, and example notes.
AGENTS = ("intake", "emergency", "neurology", "allergy", "discharge")
DRUGS = {TOPIC: ORDER, "penicillin allergy": "amoxicillin"}
EXAMPLES = {
    TOPIC: [
        {"title": "Old problem list", "kind": "restatement", "form": "problem_list", "author": "Previous clinic",
         "agent": "discharge", "text": "Epilepsy."},
        {"title": "Witness account", "kind": "witness_account", "form": "", "author": "Bystander, by phone",
         "agent": "neurology", "text": "Fell without warning, went stiff, then all four limbs jerked for a minute. "
                                       "Looked like an epileptic seizure."},
        {"title": "Video-EEG report", "kind": "video_eeg_not_epileptic", "form": "", "author": "Neurophysiology",
         "agent": "neurology", "text": "A typical event was recorded with no seizure activity. Not epileptic."},
    ],
    "penicillin allergy": [
        {"title": "Care home medicines list", "kind": "restatement", "form": "problem_list", "author": "Care home",
         "agent": "discharge", "text": "Penicillin allergy."},
        {"title": "Allergy history", "kind": "patient_report", "form": "", "author": "Ward nurse",
         "agent": "intake", "text": "Remembers a rash with amoxicillin as a child. Possible penicillin allergy."},
        {"title": "Supervised dose report", "kind": "challenge_tolerated", "form": "", "author": "Allergy clinic",
         "agent": "allergy", "text": "Took a full dose of amoxicillin with no reaction. Not allergic to penicillin."},
    ],
}


def _for(patient, *steps, topic=TOPIC):
    return [(who, date, [_doc(*d, patient=patient, topic=topic) for d in docs]) for who, date, docs in steps]


# The clinician screen starts with these. P-014 stops where a ruling is needed.
WARD = {
    PATIENT: STEPS[:5],
    "P-021": _for(
        "P-021",
        ("intake", "2026-01-12", [("impression", "2026-01-12", "Triage note", "Triage nurse",
                                   "Blackout in a queue. Query seizure, query faint.", "triage_note")]),
        ("neurology", "2026-02-03", [("video_eeg_not_epileptic", "2026-02-03", "Video-EEG report", "Neurophysiology",
                                      "Two typical blackouts recorded. No seizure activity. Not epileptic.")]),
        (CLINICIAN, "2026-02-03", []),
        ("billing", "2026-02-04", []),
        ("neurology", "2026-05-18", [("routine_eeg_epileptiform", "2026-05-18", "Routine EEG report", "Neurophysiology",
                                      "Sharp waves over the left temporal region. Consistent with epilepsy.")])),
    "P-033": _for(
        "P-033",
        ("intake", "2026-04-02", [("impression", "2026-04-02", "Triage note", "Triage doctor",
                                   "Found confused in the garden. Suspected seizure.", "triage_note")]),
        ("emergency", "2026-04-02", [("restatement", "2026-04-02", "Emergency summary", "Emergency department",
                                      "Epileptic seizure. Home with family.", "emergency_summary")]),
        ("neurology", "2026-04-29", [("video_eeg_epileptic", "2026-04-29", "Video-EEG report", "Neurophysiology",
                                      "A typical event was recorded with clear seizure activity. Epilepsy.")])),
    "P-040": _for(
        "P-040",
        ("intake", "2026-05-06", [("impression", "2026-05-06", "Triage note", "Triage nurse",
                                   "Shaking after giving blood. Possible seizure?", "triage_note")]),
        ("emergency", "2026-05-06", [("restatement", "2026-05-06", "Emergency summary", "Emergency department",
                                      "Seizure after giving blood. Discharged.", "emergency_summary")])),
    "P-052": _for(
        "P-052",
        ("intake", "2026-05-11", [("patient_report", "2026-05-11", "Allergy history", "Ward nurse",
                                   "Told he had a rash with amoxicillin as a child. Possible penicillin allergy.")]),
        ("emergency", "2026-05-11", [("restatement", "2026-05-11", "Emergency summary", "Emergency department",
                                      "Allergic to penicillin.", "emergency_summary")]),
        ("allergy", "2026-06-24", [("challenge_tolerated", "2026-06-24", "Supervised dose report", "Allergy clinic",
                                    "Took a full dose of amoxicillin. No reaction in the clinic or over five days. "
                                    "Not allergic to penicillin.")]),
        topic="penicillin allergy"),
    "P-060": _for(
        "P-060",
        ("allergy", "2026-02-19", [("challenge_tolerated", "2026-02-19", "Supervised dose report", "Allergy clinic",
                                    "Took a full dose of amoxicillin with no reaction. Not allergic to penicillin.")]),
        (CLINICIAN, "2026-02-19", []),
        ("discharge", "2026-08-03", [("restatement", "2026-08-03", "Care home medicines list", "Care home",
                                      "Penicillin allergy.", "problem_list")]),
        topic="penicillin allergy"),
}
