"""The pages and the gateway working together: notes, orders, new patients, and other agents writing meanwhile."""
import pytest
from fastapi.testclient import TestClient

from hearsay import scenario
from hearsay.app import make_app
from hearsay.reader import ReaderDown, UnreadableNote, read
from hearsay.rules import EVIDENCE, FORMS

SEND, ALLERGY = {"X-Hearsay": "1"}, "penicillin allergy"
NOTE = {"agent": "intake", "patient": "P-101", "topic": "epilepsy", "kind": "impression", "form": "triage_note",
        "title": "Triage note", "author": "Triage nurse", "written_on": "2026-01-02", "text": "Possible seizure?"}


@pytest.fixture
def web():
    return TestClient(make_app())


def note(web, **change):
    return web.post("/api/notes", json={**NOTE, **change}, headers=SEND)


def order(web, patient, topic, emergency=False):
    return web.post("/api/orders", json={"patient": patient, "topic": topic, "drug": "a drug", "emergency": emergency},
                    headers=SEND).json()["outcome"]


def test_a_new_patient_goes_from_first_note_to_ruling_to_a_label_that_cannot_return(web):
    assert note(web).json()["status"] == "possible"
    lowered = note(web, agent="emergency", kind="restatement", form="emergency_summary", text="Seizure.").json()
    assert (lowered["said"], lowered["outcome"], lowered["status"]) == ("confirmed", "held", "possible")
    eeg = note(web, agent="neurology", kind="video_eeg_not_epileptic", form="", text="No seizure activity.").json()
    assert eeg["outcome"] == "needs_clinician" and eeg["waiting"]
    item = next(w for w in web.get("/api/ward").json()["waiting"] if w["patient"] == "P-101")
    web.post("/api/rulings", headers=SEND, json={"clinician": scenario.CLINICIAN, "patient": "P-101", "topic": "epilepsy",
                                                 "status": "ruled_out", "read": [e["id"] for e in item["evidence"]]})
    back = note(web, agent="discharge", kind="restatement", form="problem_list", text="Epilepsy.").json()
    assert (back["outcome"], back["status"], back["waiting"]) == ("held", "ruled_out", False)
    assert order(web, "P-101", "epilepsy") == "ask_first"


def test_a_note_without_a_diagnosis_backs_what_the_agent_already_thought(web):
    quiet = {"kind": "witness_account", "form": "", "text": "Both arms jerked for ten seconds."}
    assert note(web, **quiet).json()["outcome"] == "filed"
    note(web, agent="neurology", text="Epilepsy.")
    assert note(web, agent="neurology", **quiet).json()["status"] == "probable"


@pytest.mark.parametrize("problem", [ReaderDown("No key."), UnreadableNote("Declined.")])
def test_a_note_the_reader_cannot_read_is_kept_and_said_so(problem):
    def broken(*_):
        raise problem
    web = TestClient(make_app(reader=broken))
    got = note(web, topic=ALLERGY, kind="patient_report", text="Penicillin allergy.").json()
    assert got["said"] is None and "filed, but it couldn't be read" in got["reason"]
    assert order(web, "P-101", ALLERGY) == "ask_first"          # an unread note isn't treated as good news


def test_the_chosen_reader_reads_the_notes():
    heard = []
    web = TestClient(make_app(reader=lambda text, topic, caution: heard.append((text, topic)) or "possible"))
    assert note(web, text="Anything.").json()["said"] == "possible" and heard == [("Anything.", "epilepsy")]


@pytest.mark.parametrize("change", [
    {"patient": ""}, {"patient": "a b"}, {"patient": "P" * 41}, {"topic": "gout"}, {"kind": "hunch"}, {"form": "memo"},
    {"agent": scenario.CLINICIAN}, {"agent": "stranger"}, {"title": " "}, {"author": ""}, {"text": "\n"},
    {"text": "x" * 20_001}, {"written_on": "yesterday"}, {"written_on": "2999-01-01"}])
def test_a_bad_note_is_refused_and_nothing_is_written(web, change):
    before = web.get("/api/changes").json()
    got = note(web, **change)
    assert got.status_code == 422 and isinstance(got.json()["detail"], str)
    assert web.get("/api/changes").json() == before


def test_other_websites_cannot_send_notes_or_orders(web):
    assert web.post("/api/notes", json=NOTE).status_code == 422
    assert web.post("/api/orders", json={"patient": "P-101", "topic": "epilepsy", "drug": "x"}).status_code == 422
    assert web.get("/api/notes").status_code == web.get("/api/orders").status_code == 405


@pytest.mark.parametrize("patient, topic, usual", [
    ("P-014", "epilepsy", "ask_first"), ("P-052", ALLERGY, "ask_first"), ("P-060", ALLERGY, "supported"),
    ("P-999", ALLERGY, "nothing_on_file"), ("P-999", "epilepsy", "ask_first")])
def test_orders_are_checked_from_the_page(web, patient, topic, usual):
    assert order(web, patient, topic) == usual
    assert order(web, patient, topic, emergency=True) == "go_ahead_emergency"


def test_an_open_page_can_tell_that_another_agent_wrote_something():
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "file_document", "arguments": {
        "agent": "their-bot", "patient": "P-300", "topic": "epilepsy", "kind": "witness_account", "title": "Call",
        "author": "Friend", "text": "Jerking.", "written_on": "2026-01-02"}}}
    with TestClient(make_app()) as web:
        before = web.get("/api/changes").json()["version"]
        web.get("/api/ward"), order(web, "P-014", "epilepsy")
        assert web.get("/api/changes").json()["version"] == before          # looking isn't a change
        web.post("/mcp", json=call, headers={"Accept": "application/json, text/event-stream", "Host": "127.0.0.1:8000"})
        assert web.get("/api/changes").json()["version"] > before
        assert "P-300" in [p["patient"] for p in web.get("/api/ward").json()["settled"]]


def test_every_example_and_choice_offered_works(web):
    choices = web.get("/api/choices").json()
    assert set(choices["topics"]) == set(EVIDENCE) and choices["forms"] == FORMS
    for topic, offered in choices["topics"].items():
        assert set(offered["kinds"]) == set(EVIDENCE[topic])
        for n, example in enumerate(offered["examples"]):
            assert read(example["text"], topic)
            assert note(web, topic=topic, patient=f"P-2{n}", **example).status_code == 200


def test_a_document_without_a_conclusion_is_not_called_a_claim_without_evidence(web):
    about = {"patient": "P-101", "topic": ALLERGY}
    note(web, topic=ALLERGY, kind="recorded_reaction", form="", text="Hives within the hour.")
    texts = [web.post("/api/orders", json={**about, "drug": "amoxicillin"}, headers=SEND).json()["reason"],
             web.get("/api/patient", params=about).json()["says"], web.get("/api/fhir", params=about).text]
    assert all("conclusion" in t and "without evidence" not in t and "no original evidence" not in t for t in texts)
    assert web.get("/api/why", params=about).json()["bare"] is False
    note(web, agent="discharge", topic=ALLERGY, patient="P-102", kind="restatement", text="Penicillin allergy.")
    assert web.get("/api/why", params={**about, "patient": "P-102"}).json()["bare"] is True
