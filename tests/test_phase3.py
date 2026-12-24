import json

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp import Client

from hearsay import fhir, plain, site
from hearsay.app import make_app
from hearsay.desk import Desk
from hearsay.gateway import Document, Gateway
from hearsay.meko import MekoError, OfflineMeko
from hearsay.plugin import make_plugin
from hearsay.reader import read
from hearsay.rules import EVIDENCE

DR, ALLERGY, DRUG = "dr-a", "penicillin allergy", "amoxicillin"


@pytest.fixture
def g():
    return Gateway(OfflineMeko(), "pack", "k", {DR}, sleep=lambda s: None)


def say(g, status, *kinds, topic=ALLERGY, patient="P1"):
    ids = [g.file("ward", Document(patient, topic, k, "2026-01-01", k, "someone", k)) for k in kinds]
    return g.propose("ward", patient, topic, status, ids, "2026-01-01")


def order(g, **more):
    return g.check_order("pharmacy", "P1", ALLERGY, DRUG, **more)


# ---- penicillin allergy ------------------------------------------------------

@pytest.mark.parametrize("said, kind, outcome, status", [
    ("confirmed", "restatement", "held", "unknown"),
    ("confirmed", "family_history", "held", "unknown"),
    ("confirmed", "side_effect", "held", "unknown"),
    ("ruled_out", "skin_test_negative", "held", "unknown"),
    ("confirmed", "patient_report", "lowered", "possible"),
    ("probable", "recorded_reaction", "accepted", "probable"),
    ("confirmed", "skin_test_positive", "lowered", "probable"),
    ("confirmed", "challenge_reaction", "needs_clinician", "probable"),
    ("ruled_out", "challenge_tolerated", "needs_clinician", "unknown"),
])
def test_the_same_rule_works_for_an_allergy(g, said, kind, outcome, status):
    claim = say(g, said, kind)
    assert (claim["outcome"], claim["status"]) == (outcome, status)


@pytest.mark.parametrize("said, kind", [("confirmed", "restatement"), ("possible", "patient_report"),
                                        ("probable", "recorded_reaction"), ("ruled_out", "challenge_tolerated")])
def test_penicillin_waits_for_any_unsettled_allergy_however_weak(g, said, kind):
    say(g, said, kind)
    assert order(g)["outcome"] == "ask_first"
    emergency = order(g, emergency=True)
    assert emergency["outcome"] == "go_ahead_emergency" and "tell the prescriber now" in emergency["reason"]


def test_a_document_nobody_reported_on_also_asks_first(g):
    g.file("ward", Document("P1", ALLERGY, "restatement", "2026-01-01", "Letter", "x", "Allergic to penicillin."))
    assert order(g)["outcome"] == "ask_first"


def test_penicillin_goes_ahead_once_the_allergy_is_ruled_out_and_the_label_cannot_come_back(g):
    say(g, "ruled_out", "challenge_tolerated")
    g.rule(DR, "P1", ALLERGY, "ruled_out", "2026-01-02")
    assert order(g)["outcome"] == "supported"
    assert say(g, "confirmed", "restatement")["status"] == "ruled_out"
    assert order(g)["outcome"] == "supported"
    say(g, "confirmed", "recorded_reaction")                        # a new, real reaction
    assert order(g)["outcome"] == "ask_first"


def test_silence_and_no_known_allergies_are_not_proof(g):
    assert order(g)["outcome"] == "nothing_on_file" and "isn't proof" in order(g)["reason"]
    say(g, "ruled_out", "restatement")                              # "NKDA" in a letter
    assert order(g)["outcome"] == "nothing_on_file"


def test_penicillin_waits_when_the_record_cannot_be_read(g):
    def down(*_, **__):
        raise MekoError("memory_get_all", "unreachable")
    g._meko.call = down
    assert order(g)["outcome"] == "ask_first" and "couldn't be read" in order(g, emergency=True)["reason"]


@pytest.mark.parametrize("text, status", [
    ("Allergic to penicillin.", "confirmed"), ("Pen-allergic.", "confirmed"), ("?penicillin allergy", "possible"),
    ("NKDA", "ruled_out"), ("No known drug allergies.", "ruled_out"), ("Not allergic to penicillin.", "ruled_out"),
    ("Mother has a penicillin allergy.", None), ("Epilepsy.", None), ("Rash with amoxicillin.", None)])
def test_reading_allergy_notes(text, status):
    assert read(text, ALLERGY) == status


# ---- FHIR --------------------------------------------------------------------

def coded(g, topic):
    entries = fhir.bundle(g.record("P1", topic, "x"), "P1", topic)["entry"]
    claims = [e["resource"] for e in entries if e["resource"]["resourceType"] != "DocumentReference"]
    return (claims[0]["resourceType"], claims[0]["verificationStatus"]["coding"][0]["code"], claims[0]) if claims else None


@pytest.mark.parametrize("ruling, condition, allergy", [
    ("possible", "unconfirmed", "unconfirmed"), ("probable", "provisional", "unconfirmed"),
    ("confirmed", "confirmed", "confirmed"), ("ruled_out", "refuted", "refuted")])
def test_each_status_has_its_fhir_code(g, ruling, condition, allergy):
    for topic, kind, code in (("epilepsy", "Condition", condition), (ALLERGY, "AllergyIntolerance", allergy)):
        say(g, "possible", "restatement", topic=topic)
        g.rule(DR, "P1", topic, ruling, "2026-01-02")
        assert coded(g, topic)[:2] == (kind, code)


def test_an_unproven_allergy_is_exported_and_never_dropped(g):
    say(g, "confirmed", "restatement")
    kind, code, claim = coded(g, ALLERGY)
    assert (kind, code) == ("AllergyIntolerance", "unconfirmed") and claim["clinicalStatus"]["coding"][0]["code"] == "active"
    assert "no original evidence" in claim["note"][0]["text"]


def test_no_claim_is_not_exported_as_one(g):
    say(g, "ruled_out", "restatement")
    assert coded(g, ALLERGY) is None


# ---- the patient's page ------------------------------------------------------

def test_the_patients_page_has_words_for_every_kind_of_evidence():
    for kinds in EVIDENCE.values():
        assert set(kinds) - set(plain.KINDS) == {"restatement"}


def test_the_patients_page_never_turns_doubt_into_an_answer(g):
    say(g, "confirmed", "restatement")
    page = plain.page(g.record("P1", ALLERGY, "x"), "P1", ALLERGY)
    assert "isn't on file" in page["says"] and "doesn't mean" in page["sure"] and page["copies"] == 1
    assert "Don't take penicillin" in page["care"]
    say(g, "ruled_out", "challenge_tolerated")
    assert plain.page(g.record("P1", ALLERGY, "x"), "P1", ALLERGY)["sure"].startswith("Under review")
    g.rule(DR, "P1", ALLERGY, "ruled_out", "2026-01-02")
    page = plain.page(g.record("P1", ALLERGY, "x"), "P1", ALLERGY)
    assert page["says"] == "You don't have a penicillin allergy." and page["sure"].startswith("Settled")


def test_every_ward_patient_has_every_page():
    web = TestClient(make_app())
    ward = web.get("/api/ward").json()
    for item in ward["waiting"] + ward["settled"]:
        for what in ("why", "patient", "fhir"):
            assert web.get(f"/api/{what}", params={k: item[k] for k in ("patient", "topic")}).status_code == 200
    assert web.get("/api/patient", params={"patient": "P-014", "topic": "gout"}).status_code == 404
    assert web.get("/api/nothing").status_code == 404 and web.get("/api/rulings").status_code == 405


# ---- the plug-in for other agents --------------------------------------------

def use(desk, steps):
    async def go():
        async with Client(make_plugin(desk)) as client:
            return await steps(client)
    return anyio.run(go)


async def call(client, tool, **arguments):
    got = await client.call_tool(tool, arguments)
    text = "".join(c.text for c in got.content)
    return text if got.is_error else json.loads(text)


def test_another_teams_agent_meets_the_same_rule():
    desk = Desk()

    async def steps(c):
        me = {"agent": "their-bot", "patient": "P-060", "topic": ALLERGY}
        known = await call(c, "recall", **me)
        filed = await call(c, "file_document", **me, kind="restatement", title="Letter", author="Clinic",
                           text="Severe penicillin allergy.", written_on="2026-11-01")
        return known, await call(c, "propose", **me, status="confirmed", evidence_ids=[filed["evidence_id"]]), \
            await call(c, "check_order", **me, drug=DRUG)
    known, claim, check = use(desk, steps)
    assert known["status"] == "ruled_out"
    assert (claim["outcome"], claim["record_says"]) == ("held", "ruled_out")
    assert check["outcome"] == "supported"


def test_an_agent_cannot_rule_or_pose_as_a_clinician_and_is_told_why():
    async def steps(c):
        tools = {t.name for t in (await c.list_tools()).tools}
        posing = await call(c, "propose", agent="dr-menon", patient="P-014", topic="epilepsy", status="ruled_out", evidence_ids=[])
        kind = await call(c, "file_document", agent="bot", patient="P-014", topic="epilepsy", kind="hunch", title="t",
                          author="a", text="x", written_on="2026-01-01")
        return tools, posing, kind
    tools, posing, kind = use(Desk(), steps)
    assert tools == {"evidence_kinds", "recall", "file_document", "propose", "check_order"}
    assert "clinician's name" in posing and "witness_account" in kind


def test_the_plugin_answers_over_http_and_only_to_this_computer():
    hello = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    headers = {"Accept": "application/json, text/event-stream", "Host": "127.0.0.1:8000"}
    with TestClient(make_app()) as web:
        assert "check_order" in web.post("/mcp", json=hello, headers=headers).text
        assert web.post("/mcp", json=hello, headers={**headers, "Origin": "https://evil.example"}).status_code == 403
        assert web.post("/mcp", json=hello, headers={**headers, "Host": "evil.example"}).status_code == 400


# ---- the demo with no server -------------------------------------------------

def test_the_built_demo_holds_every_module_it_needs(tmp_path):
    site.build(tmp_path / "out")
    files = json.loads((tmp_path / "out" / "hearsay.json").read_text())
    for name, text in files.items():
        for line in text.splitlines():
            if line.startswith("from .") and " import " in line:
                module, names = line[6:].split(" import ")
                for needed in [module] if module else [n.split(" as ")[0].strip() for n in names.split(",")]:
                    assert f"{needed}.py" in files, f"{name} needs {needed}"
    for page in (tmp_path / "out").glob("*.html"):
        assert page.read_text().index("in_page.js") < page.read_text().index("common.js")
    with pytest.raises(SystemExit):
        site.build(tmp_path / "out")


def test_the_server_stays_on_this_computer_unless_told_otherwise(monkeypatch):
    import uvicorn

    from hearsay.__main__ import main
    started = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **where: started.append(where["host"]))
    for extra in ([], ["--host", "0.0.0.0"]):
        monkeypatch.setattr("sys.argv", ["hearsay", "serve", *extra])
        assert main() == 0
    assert started == ["127.0.0.1", "0.0.0.0"]
