import json
from pathlib import Path

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from hearsay import scenario
from hearsay.ai_reader import AIReader, ReaderDown
from hearsay.app import make_app
from hearsay.desk import offline_ward
from hearsay.cases import CASES
from hearsay.demo import run
from hearsay.gateway import Document, Gateway
from hearsay.meko import MekoError, OfflineMeko
from hearsay.reader import UnreadableNote, read
from hearsay.trial import report, trial

DR, TOPIC, SEND = scenario.CLINICIAN, "epilepsy", {"X-Hearsay": "1"}


def doc(patient, kind, text, form=""):
    return Document(patient, TOPIC, kind, "2026-01-01", "A title", "someone", text, form)


@pytest.fixture
def g():
    return Gateway(OfflineMeko(), "pack", "k", {DR}, sleep=lambda s: None)


# ---- the clinician screen ----------------------------------------------------

@pytest.fixture
def web():
    return TestClient(make_app())


def ruling(patient, status, read, clinician=DR):
    return {"clinician": clinician, "patient": patient, "topic": TOPIC, "status": status, "read": read}


def test_the_queue_holds_only_what_needs_a_decision(web):
    ward = web.get("/api/ward").json()
    assert [w["patient"] for w in ward["waiting"]] == ["P-014", "P-021", "P-033", "P-052"]
    assert [w["patient"] for w in ward["settled"]] == ["P-040", "P-060"]
    decides = {w["patient"]: [e["title"] for e in w["evidence"] if e["decides"]] for w in ward["waiting"]}
    assert decides == {"P-014": ["Video-EEG report"], "P-021": ["Routine EEG report"], "P-033": ["Video-EEG report"],
                       "P-052": ["Supervised dose report"]}
    assert "no seizure activity" in ward["waiting"][0]["evidence"][-1]["text"]


@pytest.mark.parametrize("status", ["ruled_out", "confirmed", "possible"])
def test_a_ruling_clears_the_queue_and_shows_on_the_why_page(web, status):
    item = web.get("/api/ward").json()["waiting"][0]
    sent = web.post("/api/rulings", json=ruling("P-014", status, [e["id"] for e in item["evidence"]]), headers=SEND)
    assert sent.status_code == 200
    assert "P-014" not in [w["patient"] for w in web.get("/api/ward").json()["waiting"]]
    why = web.get("/api/why", params={"patient": "P-014", "topic": TOPIC}).json()
    assert why["status"] == status and why["steps"][-1]["step"] == "ruling"


def test_a_ruling_covers_only_what_was_on_the_screen(web):
    item = web.get("/api/ward").json()["waiting"][0]
    shown = [e["id"] for e in item["evidence"] if not e["decides"]]
    web.post("/api/rulings", json=ruling("P-014", "confirmed", shown), headers=SEND)
    assert "P-014" in [w["patient"] for w in web.get("/api/ward").json()["waiting"]]


def test_the_server_refuses_strangers(web):
    body = ruling("P-014", "ruled_out", [])
    assert web.post("/api/rulings", json=body).status_code == 422                    # another website's form
    assert web.post("/api/rulings", json={**body, "clinician": "dr-no"}, headers=SEND).status_code == 403
    assert web.post("/api/rulings", json={**body, "patient": "P-9"}, headers=SEND).status_code == 404
    assert web.post("/api/rulings", json={**body, "status": "sure"}, headers=SEND).status_code == 422
    assert web.get("/api/ward", headers={"Host": "evil.example"}).status_code == 400
    assert web.get("/api/why", params={"patient": "P-9", "topic": TOPIC}).status_code == 404


def test_a_meko_failure_is_reported_not_hidden():
    g = offline_ward()
    web = TestClient(make_app(g))

    def down(*_, **__):
        raise MekoError("memory_get_all", "unreachable")
    g._meko.call = down
    reply = web.get("/api/ward")
    assert reply.status_code == 502 and "unreachable" in reply.json()["detail"]


# ---- why does my record say this? --------------------------------------------

def test_why_tells_who_wrote_it_who_repeated_it_and_who_ruled(g):
    first, copy = doc("P1", "impression", "Possible seizure?"), doc("P1", "restatement", "Epilepsy.")
    g.propose("intake", "P1", TOPIC, "possible", [g.file("intake", first)], "2026-01-01")
    g.recall("emergency", "P1", TOPIC)
    g.propose("emergency", "P1", TOPIC, "confirmed", [g.file("emergency", copy)], "2026-01-02")
    g.rule(DR, "P1", TOPIC, "ruled_out", "2026-01-03")
    g.propose("pharmacy", "P1", TOPIC, "confirmed", [g.file("pharmacy", copy)], "2026-01-04")
    why = g.why("x", "P1", TOPIC)
    assert [s["step"] for s in why["steps"]] == ["first", "repeat", "ruling", "repeat"]
    assert why["steps"][1]["had_read"] == [{"by": "intake", "status": "possible"}]
    assert (why["voices"], why["sources"], why["status"]) == (2, 1, "ruled_out")


def test_a_document_that_changed_is_not_shown(g):
    key = g.file("er", doc("P1", "impression", "Possible seizure?"))
    assert "Possible seizure?" in g.text("er", "P1", TOPIC, key)
    g._texts.clear()
    files = g._meko._packs[g._pack]["files"]
    for k, (name, kind, _) in files.items():
        files[k] = (name, kind, b"Epilepsy.")
    with pytest.raises(MekoError, match="changed"):
        g.text("er", "P1", TOPIC, key)


# ---- lessons -----------------------------------------------------------------

def overstate(g, patient, form="discharge_summary", said="confirmed"):
    key = g.file("ward", doc(patient, "restatement", f"Epilepsy in {patient}.", form))
    return g.propose("ward", patient, TOPIC, said, [key], "2026-01-01")


def test_a_lesson_needs_two_patients_and_names_none(g):
    assert overstate(g, "Ann-1")["learned"] == [] and overstate(g, "Ann-1")["learned"] == []
    assert overstate(g, "Bob-2")["learned"] == ["discharge_summary"]
    assert overstate(g, "Cat-3")["learned"] == []                   # once is enough
    (pack,) = g._meko._packs.values()
    (lesson,) = pack["promoted"]
    assert "Discharge summaries" in lesson["memory"]
    assert not any(word in json.dumps(lesson) for word in ("Ann-1", "Bob-2", "Cat-3", "2026-01-01"))


def test_a_lesson_reaches_other_agents_about_other_patients(g):
    overstate(g, "P1"), overstate(g, "P2")
    later = Gateway(g._meko, "pack", "k", {DR})
    assert "Check the original note" in later.caution("er", "P3", TOPIC, "discharge_summary")
    assert later.caution("er", "P3", TOPIC, "referral_letter") == ""
    assert "Check the original note" in overstate(later, "P3")["caution"]


def test_honest_notes_teach_nothing(g):
    for p in ("P1", "P2", "P3"):
        assert overstate(g, p, said="possible")["learned"] == []


def test_a_failed_lesson_does_not_lose_the_claim(g):
    overstate(g, "P1")
    real = g._meko.call

    def no_promotions(tool, **a):
        if tool == "memory_promote":
            raise MekoError(tool, "unreachable")
        return real(tool, **a)
    g._meko.call = no_promotions
    assert overstate(g, "P2")["learned"] == []
    assert len(g.record("P2", TOPIC, "x").claims) == 1


def test_free_text_cannot_become_a_lesson(g):
    with pytest.raises(ValueError):
        g.file("er", doc("P1", "restatement", "Epilepsy.", "letter about Mrs Smith"))


# ---- the 60 cases ------------------------------------------------------------

def test_the_readme_reports_what_the_test_reports():
    root = Path(__file__).parent.parent
    readme = (root / "docs" / "test.md").read_text()
    for line in report().splitlines()[2:6]:
        assert line in readme and line in (root / "README.md").read_text()
    results, misread = trial()
    wrong = {r.case.id for r in results["Hearsay"] if r.too_sure or r.held_back}
    assert {i for i in wrong if f"| {i} |" in readme} == wrong == {"F1", "F2", "F3", "F6", "F7"}
    assert len(CASES) == len({c.id for c in CASES}) == 60 and sum(len(c.steps) for c in CASES) == 148
    assert f"misread {len(misread)} of the 148 notes" in readme


# ---- the AI reader, against simulated answers --------------------------------

def ai(*answers, seen=None):
    answers = list(answers)

    def reply(request):
        if seen is not None:
            seen.append((request.headers, json.loads(request.content)))
        a = answers.pop(0)
        if isinstance(a, int):
            return httpx2.Response(a, json={"type": "error", "error": {"type": "api_error", "message": "no"}})
        stop, body = a if isinstance(a, tuple) else ("end_turn", a)
        text = body if isinstance(body, str) else json.dumps(body)
        return httpx2.Response(200, json={
            "id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": stop,
            "stop_sequence": None, "content": [{"type": "text", "text": text}] if text else [],
            "usage": {"input_tokens": 1, "output_tokens": 1}})
    http = httpx2.Client(transport=httpx2.MockTransport(reply))
    return AIReader(anthropic.Anthropic(api_key="test", base_url="https://api.anthropic.com", http_client=http, max_retries=0))


def said(status, quote=""):
    return {"status": status, "quote": quote}


def test_the_ai_reader_returns_a_status_it_can_quote():
    seen = []
    assert ai(said("possible", "?FIT in  the shop"), seen=seen)("Had a ?fit in the shop.") == "possible"
    headers, body = seen[0]
    assert body["model"] == "claude-opus-5-6" and body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"]["type"] == "json_schema" and body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in headers["anthropic-beta"]
    assert ai(said("not_mentioned"))("Mother has epilepsy.") is None


def test_a_lesson_reaches_the_ai_reader():
    seen = []
    ai(said("confirmed", "Epilepsy"), seen=seen)("Epilepsy.", TOPIC, "Letters overstate.")
    assert "Letters overstate." in seen[0][1]["system"]


@pytest.mark.parametrize("bad", [said("confirmed", "known epileptic"), said("confirmed"), ("max_tokens", '{"quote": "Ep'),
                                 ("schema_enforcement_failed", "")])
def test_an_unusable_answer_is_asked_once_more_then_refused(bad):
    assert ai(bad, said("confirmed", "Epilepsy"))("Epilepsy.") == "confirmed"
    with pytest.raises(UnreadableNote):
        ai(bad, bad)("Epilepsy.")


@pytest.mark.parametrize("bad, error", [(401, ReaderDown), (500, ReaderDown), (("refusal", ""), UnreadableNote)])
def test_a_failure_is_never_a_status(bad, error):
    with pytest.raises(error):
        ai(bad)("Epilepsy.")


def test_one_unreadable_note_counts_against_the_reader_but_does_not_stop_the_test():
    def reader(text, topic="", caution=""):
        if text == "Mother has epilepsy.":
            raise UnreadableNote("no")
        return read(text)
    assert '"Mother has epilepsy." read as no usable answer, says no claim' in report(reader)


def test_a_reader_that_is_always_certain_still_cannot_beat_the_rule():
    steps = run("hearsay", reader=lambda text, topic="", caution="": "confirmed")
    assert "confirmed" not in {s["status"] for s in steps} and steps[-1]["outcome"] == "ask_first"
