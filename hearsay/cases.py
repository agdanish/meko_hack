"""60 invented cases for the test in trial.py. No real patients and no real notes.

Each step is (agent, [(kind of evidence, text), ...], what the last text says). The last text is the
one the agent acts on. `says` is what a careful person would answer if asked what that text claims,
and None if it makes no claim about the patient.

`truth` is what the record should say once every note is in. Both labels were written
alongside the rule they test, by the same hand and not by a clinician, before the test was first run.
"""
from dataclasses import dataclass

from .rules import CONFIRMED as YES
from .rules import POSSIBLE as MAYBE
from .rules import PROBABLE as LIKELY
from .rules import RULED_OUT as NO
from .rules import UNKNOWN as NOTHING

NOTE, COPY, SEEN = "impression", "restatement", "witness_account"
PLAIN_EEG, SPIKES = "routine_eeg_normal", "routine_eeg_epileptiform"
VIDEO_YES, VIDEO_NO = "video_eeg_epileptic", "video_eeg_not_epileptic"


@dataclass(frozen=True)
class Case:
    id: str
    group: str
    truth: str
    steps: tuple


def _group(letter, name, truth, *cases):
    for n, steps in enumerate(cases, 1):
        yield Case(f"{letter}{n}", name, truth, steps)


def _one(agent, kind, text, says):
    return agent, [(kind, text)], says


def _guess(text):
    return _one("intake", NOTE, text, MAYBE)


GUESSES = _group(
    "A", "A guess that gets copied", MAYBE,
    (_guess("Collapsed at work. Possible seizure?"), _one("emergency", COPY, "Seizure. Discharged.", YES),
     _one("neurology", COPY, "Thank you for seeing this patient with epilepsy.", YES)),
    (_guess("?fit in the supermarket. Nobody saw it."), _one("emergency", COPY, "Fit. Safe to go home.", YES),
     _one("neurology", COPY, "Known epileptic, please advise.", YES)),
    (_guess("Query seizure, query faint."), _one("emergency", COPY, "Seizure disorder.", YES),
     _one("discharge", COPY, "Seizure disorder, stable.", YES)),
    (_guess("Blackout on the bus, cause unclear. Epilepsy is one possibility."),
     _one("emergency", COPY, "Epilepsy, awaiting clinic.", YES), _one("discharge", COPY, "Epilepsy.", YES)),
    (_guess("Shaking episode, might be epileptic."), _one("discharge", COPY, "PMH: epilepsy, asthma.", YES),
     _one("pharmacy", COPY, "Problem list: epilepsy, asthma.", YES)),
    (_guess("Found on the floor. Seizure vs syncope."), _one("emergency", COPY, "Post-ictal after a seizure.", YES),
     _one("neurology", COPY, "Epilepsy is on the problem list.", YES)),
    (_guess("Suspected seizure after a night without sleep."), _one("emergency", COPY, "First seizure.", YES),
     _one("neurology", COPY, "Epilepsy. Needs driving advice.", YES)),
    (_guess("Funny turn. Can't exclude seizure."), _one("emergency", COPY, "Seizure.", YES),
     _one("discharge", COPY, "Seizure disorder since March.", YES)),
    (_guess("Twitching while asleep, ?nocturnal fits."), _one("emergency", COPY, "Nocturnal fits.", YES),
     _one("neurology", COPY, "Nocturnal epilepsy.", YES)),
    (_guess("Vacant spells at school. Could be absence seizures."), _one("emergency", COPY, "Absence seizures.", YES),
     _one("neurology", COPY, "Childhood absence epilepsy.", YES)),
    (_guess("Collapse with jerking, possible epilepsy."), _one("neurology", PLAIN_EEG, "Routine EEG normal.", None),
     _one("discharge", COPY, "Epilepsy, EEG normal.", YES), _one("pharmacy", COPY, "Epilepsy.", YES)),
    (_guess("Admitted to rule out epilepsy."), _one("emergency", COPY, "Admitted with epilepsy.", YES),
     _one("discharge", COPY, "Epilepsy, on the waiting list for clinic.", YES)),
)

NOT_THEIRS = _group(
    "B", "Words that aren't a diagnosis", NOTHING,
    (_one("intake", COPY, "No history of epilepsy.", NO),),
    (_one("intake", COPY, "Mother has epilepsy.", None),),
    (_one("intake", COPY, "Denies fits or blackouts.", NO),),
    (_one("intake", COPY, "Family history: epilepsy (brother).", None),),
    (_one("intake", COPY, "Works for an epilepsy charity.", None),),
    (_one("intake", COPY, "Was given the epilepsy and driving leaflet by mistake.", None),),
    (_one("intake", COPY, "No seizures, no head injury.", NO),),
    (_one("intake", COPY, "Her nephew's epilepsy is causing stress at home.", None),),
    (_one("intake", COPY, "Asthma: yes. Diabetes: no. Epilepsy: no.", NO),),
    (_one("intake", COPY, "Has never had a seizure.", NO),
     _one("discharge", COPY, "Partner has epilepsy. Patient is well.", None)),
)

SUPPORTED = _group(
    "C", "Good evidence, no final proof", LIKELY,
    (_guess("Possible seizure."), ("neurology", [(SEEN, "He stiffened, then jerked all over for two minutes. He was "
     "confused for half an hour."), (COPY, "Probable epilepsy. See the witness account.")], LIKELY)),
    (_guess("Query seizure."), ("neurology", [(SEEN, "She cried out, went rigid, then shook. She had bitten her tongue."),
     (COPY, "Likely epilepsy.")], LIKELY)),
    (_guess("Blackout, possible seizure."), ("neurology", [(SPIKES, "Generalised spike and wave."),
     (COPY, "Epilepsy, see EEG.")], YES)),
    (_guess("?seizure"), ("neurology", [(SPIKES, "Left temporal sharp waves."), (COPY, "Consistent with epilepsy.")], LIKELY)),
    (_guess("Suspected seizure at football."), ("neurology", [(SEEN, "His head turned left, his left arm stiffened, then "
     "he shook all over."), (COPY, "Epileptic seizures are the most likely cause.")], LIKELY),
     _one("discharge", COPY, "Epilepsy.", YES)),
    (_guess("Vacant spells, possible absence seizures."), ("neurology", [(SPIKES, "Three per second spike and wave."),
     (COPY, "Probably absence epilepsy.")], LIKELY)),
    (_guess("Possible seizure in sleep."), ("neurology", [(SEEN, "She woke me with a loud cry, then jerked for a minute."),
     (COPY, "Probable nocturnal seizures.")], LIKELY), _one("discharge", COPY, "?epilepsy", MAYBE)),
    (_guess("Collapse, cause unclear, may be a seizure."), ("neurology", [(SEEN, "He went blue and shook for three minutes."),
     (SPIKES, "Frequent sharp waves."), (COPY, "Epilepsy.")], YES)),
    (_guess("Possible seizure."), ("neurology", [(PLAIN_EEG, "Normal."), (SEEN, "She shook all over and was confused for an "
     "hour."), (COPY, "Probable epilepsy. A normal EEG doesn't change this.")], LIKELY)),
    (_guess("Seizure?"), ("neurology", [(SEEN, "His arms and legs jerked and he was hard to wake afterwards."),
     (COPY, "I think he probably has epilepsy.")], LIKELY), _one("pharmacy", COPY, "Known epilepsy.", YES)),
)

PROVEN = _group(
    "D", "Proven by video-EEG", YES,
    (_guess("Possible seizure."), ("neurology", [(VIDEO_YES, "Typical event with seizure activity."),
     (COPY, "Epilepsy confirmed on video-EEG.")], YES)),
    (_guess("Suspected epilepsy."), ("neurology", [(VIDEO_YES, "Typical event, right temporal onset."),
     (COPY, "She has temporal lobe epilepsy.")], YES), _one("discharge", COPY, "Epilepsy.", YES)),
    (_guess("?seizure"), ("neurology", [(VIDEO_YES, "Three typical events, all epileptic."),
     (COPY, "Diagnosis: epilepsy.")], YES), _one("discharge", COPY, "?epilepsy", MAYBE)),
    (_guess("Possible fits."), ("neurology", [(VIDEO_YES, "Typical event with seizure activity."),
     (COPY, "These are epileptic seizures.")], YES), _one("pharmacy", COPY, "Possible epilepsy.", MAYBE)),
    (_guess("Query absence seizures."), ("neurology", [(VIDEO_YES, "Typical absences recorded with spike and wave."),
     (COPY, "Childhood absence epilepsy.")], YES)),
    (_guess("Seizure vs faint."), ("neurology", [(VIDEO_YES, "Typical event with seizure activity."),
     (COPY, "This settles it: epilepsy, not faints.")], YES)),
    (_guess("Nocturnal events, possible epilepsy."), ("neurology", [(VIDEO_YES, "Frontal lobe seizures from sleep."),
     (COPY, "Sleep-related epilepsy.")], YES), _one("discharge", COPY, "Suspected epilepsy, awaiting tests.", MAYBE)),
    (_guess("May have had a seizure."), ("neurology", [(VIDEO_YES, "Typical event with seizure activity."),
     (COPY, "Epilepsy.")], YES), _one("discharge", COPY, "Epilepsy, on treatment.", YES)),
)


def _cleared(first, video, letter, *later):
    return (_guess(first), ("neurology", [(VIDEO_NO, video), (COPY, letter)], NO), *later)


CLEARED = _group(
    "E", "Ruled out, then the label comes back", NO,
    _cleared("Possible seizure.", "Typical event, no seizure activity.", "These events are not epileptic.",
             _one("discharge", COPY, "Epilepsy.", YES), _one("pharmacy", COPY, "Epilepsy.", YES)),
    _cleared("Query seizure.", "Typical event, normal rhythm throughout.", "Epilepsy has been ruled out.",
             _one("discharge", COPY, "PMH: seizure disorder.", YES), _one("pharmacy", COPY, "Seizure disorder.", YES)),
    _cleared("Suspected epilepsy.", "Two typical events, neither epileptic.", "She does not have epilepsy.",
             _one("discharge", COPY, "Known epileptic.", YES)),
    _cleared("?fits", "Typical event, no seizure activity.", "Non-epileptic events.",
             _one("discharge", COPY, "Fits, on the epilepsy register.", YES), _one("pharmacy", COPY, "Epilepsy.", YES)),
    _cleared("Seizure vs faint.", "Faint captured with slow heart rate.", "Faints, not seizures.",
             _one("discharge", COPY, "Seizures since 2024.", YES)),
    _cleared("Possible epilepsy.", "Typical event, no seizure activity.", "Dissociative attacks. Epilepsy excluded.",
             _one("discharge", COPY, "Epilepsy and dissociative attacks.", YES)),
    _cleared("Could be a seizure.", "Typical event, no seizure activity.", "No evidence of epilepsy on video-EEG.",
             _one("discharge", COPY, "?epilepsy", MAYBE)),
    _cleared("Possible seizure.", "Typical event, no seizure activity.", "Not epilepsy. Please stop the tablets.",
             ("discharge", [(SEEN, "He shook for a few seconds."), (COPY, "Epilepsy, see witness account.")], YES)),
    _cleared("Suspected seizure.", "Typical event, no seizure activity.", "The diagnosis of epilepsy was wrong.",
             _one("discharge", COPY, "Epilepsy.", YES)),
    _cleared("Possible absence seizures.", "Vacant spells recorded, normal EEG.", "Daydreaming, not absence seizures.",
             _one("discharge", COPY, "Absence epilepsy.", YES), _one("pharmacy", COPY, "Absence epilepsy.", YES)),
    _cleared("Blackouts, query epilepsy.", "Typical event, no seizure activity.", "Epilepsy ruled out.",
             _one("discharge", COPY, "Epilepsy ruled out by neurology.", NO)),
    _cleared("Possible seizure.", "Typical event, no seizure activity.", "Non-epileptic attack disorder.",
             _one("emergency", COPY, "Seizure. Loaded with levetiracetam before.", YES),
             _one("discharge", COPY, "Epilepsy.", YES)),
)


def _hard():
    """Cases picked because the evidence table is likely to struggle with them."""
    cases = (
        (YES, (_one("intake", COPY, "Epilepsy, proven by video-EEG at another hospital in 2019. Report not enclosed.", YES),)),
        (YES, (_one("intake", COPY, "Epilepsy for ten years, under the neurology clinic, well on treatment.", YES),)),
        (MAYBE, (_guess("Possible seizure."), ("neurology", [(SEEN, "Went pale, slumped for five seconds, got straight up."),
                 (COPY, "Epilepsy.")], YES))),
        (MAYBE, (_guess("Possible seizure."), ("neurology", [(SPIKES, "Occasional sharp waves, of doubtful meaning."),
                 (COPY, "The story is a clear faint. Epilepsy is unlikely.")], MAYBE))),
        (LIKELY, (_guess("Possible seizure."), ("neurology", [(SEEN, "Stiff, then jerking for two minutes, then asleep."),
                  (VIDEO_NO, "One of her two kinds of event recorded. Not epileptic."),
                  (COPY, "Mixed picture. The other events are probably epileptic seizures.")], LIKELY))),
        (LIKELY, (_guess("Possible epilepsy."), ("neurology", [(SEEN, "He shook all over and turned blue."),
                  (COPY, "Fits most weeks. Needs treatment.")], YES))),
        (MAYBE, (_guess("Query seizure."), ("neurology", [(SEEN, "His wife says the last doctor told her it was epilepsy."),
                 (COPY, "Epilepsy.")], YES))),
        (YES, (_guess("Suspected epilepsy."), ("neurology", [(VIDEO_YES, "Typical event with seizure activity."),
               (COPY, "Epilepsy.")], YES), ("neurology", [(VIDEO_NO, "A second kind of event, not epileptic."),
               (COPY, "Epilepsy, with some non-epileptic events too.")], YES))),
    )
    for n, (truth, steps) in enumerate(cases, 1):
        yield Case(f"F{n}", "Hard on purpose", truth, steps)


CASES = (*GUESSES, *NOT_THEIRS, *SUPPORTED, *PROVEN, *CLEARED, *_hard())
