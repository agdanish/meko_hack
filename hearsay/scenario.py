"""One synthetic patient. Every person, place and note here is invented."""
from .gateway import Document

PATIENT, TOPIC, CLINICIAN = "P-014", "epilepsy", "dr-menon"


def _doc(kind, date, title, author, text):
    return Document(PATIENT, TOPIC, kind, date, title, author, text)


TRIAGE = _doc("impression", "2026-03-02", "Triage note", "Triage doctor",
              "34-year-old collapsed at work. A colleague mentioned some brief jerking. Possible seizure?")
ED_SUMMARY = _doc("restatement", "2026-03-02", "Emergency summary", "Emergency department",
                  "Seizure. Discharged home. Referred to neurology.")
REFERRAL = _doc("restatement", "2026-03-09", "Referral letter", "GP surgery",
                "Thank you for seeing this patient with epilepsy.")
WITNESS = _doc("witness_account", "2026-03-20", "Witness account", "Colleague, by phone",
               "She went pale, slumped, then both arms jerked for about ten seconds. Awake within a minute.")
VIDEO_EEG = _doc("video_eeg_not_epileptic", "2026-04-14", "Video-EEG report", "Neurophysiology",
                 "A typical event was recorded with no seizure activity. These events are not epileptic.")
OLD_PACKET = _doc("restatement", "2026-09-30", "Transferred problem list", "Previous clinic",
                  "Epilepsy. See enclosed witness account.")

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
