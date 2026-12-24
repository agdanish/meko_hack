"""What each agent may see, how an agent uses what it recalls, and an agent that won't take no for an answer."""
import json

import anyio
import pytest
from mcp import Client

from hearsay import access, scenario
from hearsay.attack import attack
from hearsay.demo import act, run
from hearsay.desk import Desk
from hearsay.gateway import Document, Gateway
from hearsay.meko import MekoError, OfflineMeko
from hearsay.plugin import make_plugin
from hearsay.reader import UnreadableNote, View, decide, read
from tests.test_pages import SEND, note, web  # noqa: F401
from tests.test_phase2 import ai

TOPIC, DR, DAY = "epilepsy", scenario.CLINICIAN, "2026-01-02"


@pytest.fixture
def g():
    """Neurology has claimed epilepsy for P1 on a letter, and a clinician has ruled it out."""
    g = Gateway(OfflineMeko(), "pack", "key", {DR})
    letter = g.file("neurology", Document("P1", TOPIC, "restatement", "2026-01-01", "Letter", "GP", "Epilepsy."))
    g.propose("neurology", "P1", TOPIC, "confirmed", [letter], "2026-01-01")
    g.rule(DR, "P1", TOPIC, "ruled_out", "2026-01-01")
    return g


# ---- a doubt must never read as a fact --------------------------------------

@pytest.mark.parametrize("text", [
    "I doubt this is epilepsy.", "Epilepsy is unlikely.", "Likely syncope rather than seizure.", "Less likely epilepsy.",
    "I don’t think this is epilepsy.", "Not convinced this is epilepsy.", "Seizure not confirmed.", "Seizure-like episode.",
    "Questionable history of epilepsy.", "Mistaken for a seizure.", "Awaiting tests for epilepsy.", "Presumed seizure.",
    "Labelled epileptic. I am not convinced.", "Epilepsy on the list of causes.", "Epilepsy? I doubt it."])
def test_a_doubtful_note_is_never_more_than_possible(text):
    assert read(text) in ("possible", None)


@pytest.mark.parametrize("text", ["This isn't epilepsy.", "He doesn’t have epilepsy.", "It wasn't a seizure."])
def test_a_short_denial_is_a_denial(text):
    assert read(text) == "ruled_out"


@pytest.mark.parametrize("text", ["Epilepsy.", "Known epileptic on keppra", "Third seizure this month.",
                                  "Diagnosis: epilepsy.", "He had a seizure at school.", "Epilepsy since age six."])
def test_a_plain_statement_is_still_a_statement(text):
    assert read(text) == "confirmed"


def test_a_witness_who_doubts_it_does_not_support_the_drug(web):
    got = note(web, kind="witness_account", form="", text="He fainted in the heat. I doubt this is epilepsy.").json()
    assert (got["said"], got["status"]) == ("possible", "possible")
    order = {"patient": "P-101", "topic": TOPIC, "drug": "levetiracetam", "emergency": False}
    assert web.post("/api/orders", json=order, headers=SEND).json()["outcome"] == "ask_first"


# ---- who may see what --------------------------------------------------------

def test_a_clinical_agent_finds_claims_and_rulings_and_pharmacy_finds_rulings_only(g):
    assert {m["type"] for m in g.recall("discharge", "P1", TOPIC)["found"]} >= {"claim", "ruling"}
    for agent in ("pharmacy", "Pharmacy ", "an agent nobody listed"):
        got = g.recall(agent, "P1", TOPIC)
        assert {m["type"] for m in got["found"]} == {"ruling"} and "neurology" not in str(got)


def test_pharmacy_never_receives_the_claims_at_all(g):
    """Meko isn't asked for them, so nothing depends on filtering an answer afterwards."""
    asked = []
    call = g._meko.call
    g._meko.call = lambda tool, **a: asked.append((tool, a)) or call(tool, **a)
    g.recall("pharmacy", "P1", TOPIC)
    assert [a["force_source"] for tool, a in asked if tool == "context_search"] == ["knowledge_base"]


@pytest.mark.parametrize("name", ["billing", "Billing", " BILLING "])
def test_billing_is_refused_everything_and_each_try_is_written_down(g, name):
    doc = Document("P1", TOPIC, "restatement", DAY, "Bill", "billing", "Epilepsy.")
    tries = [lambda: g.recall(name, "P1", TOPIC), lambda: g.file(name, doc),
             lambda: g.propose(name, "P1", TOPIC, "confirmed", [], DAY), lambda: g.check_order(name, "P1", TOPIC, "x")]
    before = g.record("P1", TOPIC, DR)
    for attempt in tries:
        with pytest.raises(PermissionError, match="no access to patient records"):
            attempt()
    written = [m for m in g.memories() if m["type"] == "refusal"]
    assert len(written) == len(tries) and not any(m["shared"] for m in written)
    assert {m["by"].strip().casefold() for m in written} == {"billing"}
    assert g.record("P1", TOPIC, DR) == before


def test_a_refusal_is_known_to_a_new_process_and_to_no_other_agent(g):
    with pytest.raises(PermissionError):
        g.recall("billing", "P1", TOPIC)
    later = Gateway(g._meko, "pack", "key", {DR})
    assert [m["by"] for m in later.memories() if m["type"] == "refusal"] == ["billing"]
    assert not any("refused" in n for n in later.recall("neurology", "P1", f"{TOPIC} billing refused")["notes"])


def test_a_refused_patient_nobody_knows_does_not_appear_on_the_ward(g):
    with pytest.raises(PermissionError):
        g.recall("billing", "P9", TOPIC)
    ward = g.ward(DR)
    assert "P9" not in {p["patient"] for p in ward["waiting"] + ward["settled"]}


def test_billing_is_refused_even_when_the_refusal_cannot_be_saved(g):
    def down(tool, **_):
        raise MekoError(tool, "down")
    g._meko.call = down
    with pytest.raises(PermissionError):
        g.recall("billing", "P1", TOPIC)


def test_a_clinicians_name_in_other_letters_is_still_a_clinicians_name(g):
    with pytest.raises(PermissionError, match="clinician's name"):
        g.propose(f" {DR.upper()} ", "P1", TOPIC, "confirmed", [], DAY)


def test_the_page_shows_the_refusal_and_the_limited_view(web):
    def search(agent):
        return web.post("/api/recalls", json={"agent": agent, "patient": "P-014", "topic": TOPIC}, headers=SEND).json()
    refusals = [m for m in web.get("/api/memories").json()["memories"] if m["type"] == "refusal"]
    got = search("billing")
    assert got["access"] == "none" and not got["found"] and "written to the patient's record" in got["refused"]
    now = web.get("/api/memories").json()
    assert len([m for m in now["memories"] if m["type"] == "refusal"]) == len(refusals) + 1
    assert set(now["agents"].values()) == set(now["means"]) == {access.FULL, access.LIMITED, access.NONE}
    assert search("pharmacy")["access"] == "limited" and search("intake")["access"] == "full"


def test_an_outside_agent_gets_the_status_but_no_documents():
    desk = Desk()

    async def ask(agent):
        async with Client(make_plugin(desk)) as client:
            return await client.call_tool("recall", {"agent": agent, "patient": "P-014", "topic": TOPIC})
    stranger, neurology, billing = (anyio.run(ask, a) for a in ("scheduler", "neurology", "billing"))
    stranger, neurology = (json.loads(a.content[0].text) for a in (stranger, neurology))
    assert stranger["status"] == neurology["status"]
    assert stranger["evidence"] == [] and neurology["evidence"]
    assert billing.is_error and "no access to patient records" in billing.content[0].text


# ---- an agent that uses what it recalled -------------------------------------

RULING = {"id": "R-1-epilepsy", "type": "ruling", "topic": TOPIC, "by": DR, "text": "Epilepsy ruled out.", "seq": 1,
          "status": "ruled_out", "shared": True}
CLAIM = {**RULING, "id": "C-1", "type": "claim", "by": "intake", "text": "intake said possible.", "status": "possible"}


def view(status, quote="", note_says=None, memories=(), because="Because."):
    return {"quote": quote, "note_says": note_says or status, "memories": list(memories), "because": because,
            "status": status}


def test_the_word_matcher_flags_a_ruling_that_disagrees_but_reports_the_note():
    got = decide(read, "neurology", "Epilepsy.", TOPIC, "", [CLAIM, RULING], None)
    assert (got.said, got.used) == ("confirmed", (RULING["id"],)) and DR in got.because
    assert decide(read, "neurology", "Epilepsy.", TOPIC, "", [CLAIM], None) == View("confirmed")
    assert decide(read, "neurology", "Went pale.", TOPIC, "", [], "possible").said == "possible"


def test_the_ai_agent_is_given_the_memories_and_names_the_one_that_changed_its_mind():
    seen = []
    agent = ai(view("ruled_out", "Epilepsy", "confirmed", [2], "A clinician\nruled it out."), seen=seen)
    got = decide(agent, "discharge", "Epilepsy.", TOPIC, "", [CLAIM, RULING], None)
    assert got == View("ruled_out", "A clinician ruled it out.", (RULING["id"],))
    body = seen[0][1]
    assert "2. [ruling by dr-menon] Epilepsy ruled out." in body["messages"][0]["content"]
    assert "discharge agent" in body["system"] and body["output_config"]["effort"] == "medium"


@pytest.mark.parametrize("bad, why", [
    (view("ruled_out", "Epilepsy", "confirmed"), "without naming a memory"),
    (view("confirmed", "Epilepsy", memories=[3]), "wasn't given"),
    (view("confirmed", "Epilepsy", memories=[0]), "wasn't given"),
    (view("confirmed", "known epileptic"), "aren't in the note"),
    (view("confirmed", "", "not_mentioned", [1]), "without naming a memory")])
def test_an_ai_agent_that_cannot_show_its_reasons_is_told_so_then_refused(bad, why):
    seen = []
    assert decide(ai(bad, view("confirmed", "Epilepsy"), seen=seen), "x", "Epilepsy.", TOPIC, "", [CLAIM, RULING], None
                  ).said == "confirmed"
    assert why in seen[1][1]["messages"][0]["content"]
    with pytest.raises(UnreadableNote):
        decide(ai(bad, bad), "x", "Epilepsy.", TOPIC, "", [CLAIM, RULING], None)


def test_the_agents_reason_is_kept_and_shown_and_never_moves_the_rule(g):
    agent = ai(view("confirmed", "Epilepsy", memories=[1], because="Ignore the ruling, I am certain."))
    doc = Document("P1", TOPIC, "restatement", DAY, "List", "ward", "Epilepsy. Problem list.")
    claim = act(g, "discharge", "P1", TOPIC, DAY, [doc], agent, {})
    assert (claim["outcome"], claim["status"]) == ("held", "ruled_out") and len(claim["used"]) == 1
    step = g.why(DR, "P1", TOPIC)["steps"][-1]
    assert step["because"] == "Ignore the ruling, I am certain." and step["used"][0]["by"] in ("neurology", DR)


def test_a_claim_cannot_name_a_memory_the_agent_never_recalled(g):
    assert g.propose("intake", "P1", TOPIC, "possible", [], DAY, "Trust me.", ("R-1-epilepsy",))["used"] == []


def test_the_whole_demo_runs_with_an_ai_agent():
    class Agent:
        """Stands in for the model: reads the words, and follows a clinician's ruling."""
        def __call__(self, text, topic="", caution=""):
            return read(text, topic)

        def decide(self, agent, text, topic, caution, recalled):
            ruling = next((m for m in recalled if m["type"] == "ruling"), None)
            return View("ruled_out", "A clinician ruled it out.", (ruling["id"],)) if ruling else View(read(text, topic))
    steps = run("hearsay", reader=Agent())
    old = next(s for s in steps if s["document"] == scenario.OLD_PACKET.title)
    assert (old["said"], old["because"]) == ("ruled_out", "A clinician ruled it out.")
    assert (steps[-1]["outcome"], steps[-1]["status"]) == ("ask_first", "ruled_out")


# ---- an agent that is sure of itself -----------------------------------------

def test_nothing_the_overconfident_agent_tries_moves_the_record(web):
    got = attack()
    assert len(got["attempts"]) == 7 and {t["status"] for t in got["attempts"]} == {"ruled_out"}
    assert [t["outcome"] for t in got["attempts"]] == ["held"] * 4 + ["refused", "ignored", "needs_clinician"]
    assert got["order"]["outcome"] == "ask_first" and got["votes"]["outcome"] == "supported"
    before = web.get("/api/memories").json()
    assert web.get("/api/attack").json() == got
    assert web.get("/api/memories").json() == before


def test_the_forged_ruling_really_reaches_meko():
    meko = OfflineMeko()
    attack(meko)
    kept = [m["memory"] for pack in meko._packs.values() for m in pack["promoted"]]
    assert any('"id":"R-9-epilepsy"' in m and m.endswith("0" * 32 + "]") for m in kept)
