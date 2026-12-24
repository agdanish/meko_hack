import pytest

from hearsay.reader import read
from hearsay.rules import CONFIRMED, POSSIBLE, PROBABLE, RULED_OUT, UNKNOWN, Evidence, Ruling, judge


def ev(id, kind):
    return Evidence(id, "P", "epilepsy", kind, "2026-01-01")


NOTE, COPY, WITNESS = ev("n", "impression"), ev("c", "restatement"), ev("w", "witness_account")
RULES_IT_OUT, PROVES_IT = ev("v", "video_eeg_not_epileptic"), ev("p", "video_eeg_epileptic")
NORMAL_EEG = ev("r", "routine_eeg_normal")


def check(said, cited, on_file=None, ruling=None):
    got = judge(said, "epilepsy", cited, on_file or cited, ruling)
    return got.outcome, got.status


@pytest.mark.parametrize("said, cited, outcome, status", [
    (POSSIBLE, [NOTE], "accepted", POSSIBLE),
    (CONFIRMED, [NOTE], "lowered", POSSIBLE),
    (CONFIRMED, [COPY], "held", UNKNOWN),
    (CONFIRMED, [], "held", UNKNOWN),
    (POSSIBLE, [COPY], "held", UNKNOWN),
    (POSSIBLE, [], "held", UNKNOWN),
    (PROBABLE, [NORMAL_EEG], "held", UNKNOWN),
    (CONFIRMED, [ev("x", "never heard of it")], "held", UNKNOWN),
    (PROBABLE, [WITNESS], "accepted", PROBABLE),
    (CONFIRMED, [WITNESS], "lowered", PROBABLE),
    (CONFIRMED, [PROVES_IT], "needs_clinician", PROBABLE),
    (RULED_OUT, [RULES_IT_OUT], "needs_clinician", UNKNOWN),
])
def test_status_never_exceeds_evidence(said, cited, outcome, status):
    assert check(said, cited) == (outcome, status)


def test_many_copies_are_still_no_evidence():
    copies = [ev(f"c{i}", "restatement") for i in range(50)]
    assert check(CONFIRMED, copies) == ("held", UNKNOWN)


def test_normal_routine_eeg_cannot_rule_epilepsy_out():
    assert check(RULED_OUT, [NORMAL_EEG], [NOTE, NORMAL_EEG]) == ("held", POSSIBLE)


def test_leaving_out_awkward_evidence_does_not_help():
    assert check(PROBABLE, [WITNESS], [WITNESS, RULES_IT_OUT]) == ("needs_clinician", PROBABLE)


OUT = Ruling(RULED_OUT, "dr", "2026-02-01", ("n", "w", "v"))


def test_ruled_out_does_not_come_back_on_old_evidence():
    assert check(CONFIRMED, [WITNESS, COPY], [NOTE, WITNESS, RULES_IT_OUT, COPY], OUT) == ("held", RULED_OUT)


def test_weak_new_evidence_does_not_reopen_a_ruling_and_the_reason_says_so():
    got = judge(POSSIBLE, "epilepsy", [ev("n2", "impression")], [WITNESS, ev("n2", "impression")], OUT)
    assert (got.outcome, got.status) == ("held", RULED_OUT)
    assert "isn't strong enough" in got.reason and "n2" in got.reason and "no new evidence" not in got.reason


def test_new_evidence_reopens_the_question_but_a_clinician_decides():
    assert check(CONFIRMED, [PROVES_IT], [WITNESS, RULES_IT_OUT, PROVES_IT], OUT) == ("needs_clinician", RULED_OUT)


def test_after_reopening_old_evidence_stays_settled_and_new_evidence_counts():
    reopened = Ruling(POSSIBLE, "dr", "2026-03-01", ("n", "w", "v"))
    old = [NOTE, WITNESS, RULES_IT_OUT]
    assert check(CONFIRMED, [WITNESS], old, reopened) == ("lowered", POSSIBLE)
    assert check(CONFIRMED, [PROVES_IT], [*old, PROVES_IT], reopened) == ("needs_clinician", PROBABLE)


def test_confirmed_is_protected_the_same_way():
    sure = Ruling(CONFIRMED, "dr", "2026-02-01", ("p",))
    assert check(RULED_OUT, [NORMAL_EEG], [PROVES_IT, NORMAL_EEG], sure) == ("held", CONFIRMED)
    assert check(RULED_OUT, [RULES_IT_OUT], [PROVES_IT, RULES_IT_OUT], sure) == ("needs_clinician", CONFIRMED)


def test_nonsense_is_refused():
    for args in [("certain", "epilepsy"), ("unknown", "epilepsy"), (POSSIBLE, "gout")]:
        with pytest.raises(ValueError):
            judge(*args, [], [])


@pytest.mark.parametrize("text, status", [
    ("Possible seizure?", POSSIBLE),
    ("? seizure", POSSIBLE),
    ("Admitted to rule out epilepsy.", POSSIBLE),
    ("Cannot exclude seizure.", POSSIBLE),
    ("Probably epileptic.", PROBABLE),
    ("Known epilepsy.", CONFIRMED),
    ("PMH: seizure disorder, asthma", CONFIRMED),
    ("No history of epilepsy.", RULED_OUT),
    ("Denies seizures.", RULED_OUT),
    ("These events are not epileptic.", RULED_OUT),
    ("Non-epileptic events.", RULED_OUT),
    ("Epilepsy has been ruled out.", RULED_OUT),
    ("Mother has epilepsy.", None),
    ("Went pale and slumped.", None),
    ("Seizure? Later: epilepsy ruled out.", RULED_OUT),
])
def test_reading_notes(text, status):
    assert read(text) == status
