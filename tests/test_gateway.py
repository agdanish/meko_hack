import json

import httpx
import pytest

from hearsay.demo import run
from hearsay.gateway import Document, Gateway, IncompleteRecord
from hearsay.meko import HostedMeko, MekoError, OfflineMeko

DR = "dr-a"


def gate(meko, key="k"):
    return Gateway(meko, "pack", key, {DR}, sleep=lambda s: None)


def doc(kind, text, patient="P1"):
    return Document(patient, "epilepsy", kind, "2026-01-01", kind, "someone", text)


@pytest.fixture
def meko():
    return OfflineMeko()


def rule_out(g):
    ids = [g.file("neuro", doc("witness_account", "arms jerked")),
           g.file("neuro", doc("video_eeg_not_epileptic", "event captured"))]
    g.rule(DR, "P1", "epilepsy", "ruled_out", "2026-02-01")
    return ids


def test_a_ruling_reaches_another_agent_in_another_process(meko):
    witness, _ = rule_out(gate(meko))
    later = gate(meko)                                      # nothing in common but Meko
    claim = later.propose("discharge", "P1", "epilepsy", "confirmed", [witness], "2026-09-01")
    assert (claim["outcome"], claim["status"]) == ("held", "ruled_out")
    assert later.check_order("pharmacy", "P1", "epilepsy", "drug")["outcome"] == "ask_first"


def test_the_ruling_is_in_shared_memory(meko):
    rule_out(gate(meko))
    (pack,) = meko._packs.values()
    assert len(pack["promoted"]) == 1 and "marked epilepsy ruled out" in pack["promoted"][0]["memory"]


def test_an_agent_recalls_the_shared_ruling(meko):
    rule_out(gate(meko))
    notes = gate(meko).recall("discharge", "P1", "epilepsy")["notes"]
    assert "marked epilepsy ruled out" in notes[0]


def test_the_same_document_sent_again_is_not_new_evidence(meko):
    g = gate(meko)
    witness, _ = rule_out(g)
    assert g.file("discharge", doc("witness_account", "arms jerked")) == witness


def test_a_retyped_copy_cannot_undo_a_ruling(meko):
    g = gate(meko)
    witness, _ = rule_out(g)
    copy = g.file("discharge", Document("P1", "epilepsy", "witness_account", "2026-09-01", "Copy", "x", "arms jerked"))
    claim = g.propose("discharge", "P1", "epilepsy", "confirmed", [copy], "2026-09-01")
    assert copy != witness and (claim["outcome"], claim["status"]) == ("needs_clinician", "ruled_out")
    assert g.check_order("pharmacy", "P1", "epilepsy", "drug")["outcome"] == "ask_first"


def test_a_repeated_guess_adds_nothing_but_does_not_erase_the_original(meko):
    g = gate(meko)
    copy = g.file("er", doc("restatement", "Epilepsy."))
    assert g.propose("er", "P1", "epilepsy", "confirmed", [copy], "2026-01-01")["status"] == "unknown"
    assert g.record("P1", "epilepsy", "x").status == "unknown"
    first = g.file("intake", doc("impression", "Possible seizure?"))
    g.propose("intake", "P1", "epilepsy", "possible", [first], "2026-01-01")
    g.propose("neuro", "P1", "epilepsy", "confirmed", [copy], "2026-01-02")
    assert g.record("P1", "epilepsy", "x").status == "possible"
    assert "neuro said epilepsy is confirmed. The record says possible." in g._written[-1]


def test_new_evidence_asks_for_a_clinician(meko):
    g = gate(meko)
    rule_out(g)
    fresh = g.file("neuro", doc("video_eeg_epileptic", "seizure on EEG"))
    assert g.propose("neuro", "P1", "epilepsy", "confirmed", [fresh], "2026-03-01")["outcome"] == "needs_clinician"
    g.rule(DR, "P1", "epilepsy", "confirmed", "2026-03-02")
    assert gate(meko).record("P1", "epilepsy", "x").status == "confirmed"


def test_reopening_forgets_earlier_claims(meko):
    g = gate(meko)
    witness = g.file("neuro", doc("witness_account", "arms jerked"))
    g.propose("neuro", "P1", "epilepsy", "probable", [witness], "2026-01-01")
    g.rule(DR, "P1", "epilepsy", "ruled_out", "2026-02-01")
    g.rule(DR, "P1", "epilepsy", "possible", "2026-03-01")
    assert g.record("P1", "epilepsy", "x").status == "possible"


def test_agents_cannot_rule_or_borrow_a_clinicians_name(meko):
    g = gate(meko)
    with pytest.raises(PermissionError):
        g.rule("neuro", "P1", "epilepsy", "ruled_out", "2026-01-01")
    with pytest.raises(PermissionError):
        g.propose(DR, "P1", "epilepsy", "possible", [], "2026-01-01")


def test_memories_the_gateway_did_not_write_are_ignored(meko):
    g = gate(meko)
    rule_out(g)
    chat, pack = g._chat("rogue", "P1"), g._pack
    signed = meko._packs[pack]["promoted"][0]["memory"]
    for text in ("P1 epilepsy is confirmed", signed.replace('"ruled_out"', '"confirmed"').replace('"seq":1', '"seq":2')):
        meko.call("memory_add", text=text, conversation_id=chat, datapack_id=pack)
    gate(meko, "another key").rule(DR, "P1", "epilepsy", "confirmed", "2026-05-01")
    fresh = gate(meko)
    assert fresh.record("P1", "epilepsy", "x").status == "ruled_out"
    assert fresh.recall("intake", "P1", "epilepsy confirmed")["ignored"] >= 2


def test_patients_do_not_mix(meko):
    g = gate(meko)
    witness, _ = rule_out(g)
    claim = g.propose("er", "P2", "epilepsy", "probable", [witness], "2026-01-01")
    assert claim["status"] == "unknown" and claim["unknown_cites"] == [witness]


def test_a_partial_answer_from_meko_is_never_trusted(meko):
    class Forgetful(OfflineMeko):
        def _conversation_get(self, tool, a):
            got = super()._conversation_get(tool, a)
            return {**got, "messages": got["messages"][:2] if not a["offset"] else []}
    g = gate(Forgetful())
    g.file("er", doc("impression", "one"))
    g.file("er", doc("impression", "two"))
    with pytest.raises(IncompleteRecord):
        g.file("er", doc("impression", "three"))
        g.record("P1", "epilepsy", "er")
    assert g.check_order("pharmacy", "P1", "epilepsy", "drug")["outcome"] == "ask_first"
    assert g.check_order("pharmacy", "P1", "epilepsy", "drug", emergency=True)["outcome"] == "go_ahead_emergency"


def test_long_records_are_read_page_by_page(meko):
    g = gate(meko)
    for i in range(120):
        g.file("er", doc("impression", f"note {i}"))
    assert len(gate(meko).record("P1", "epilepsy", "x").evidence) == 120


def test_the_stand_in_is_as_strict_as_meko(meko):
    pack = meko.call("datapack_create", name="pack")["datapack_id"]
    for i in range(25):
        meko.call("memory_add", text=str(i), conversation_id="c", datapack_id=pack)
    got = meko.call("memory_get_all", conversation_id="c", datapack_id=pack)
    assert (len(got["memories"]), got["total"]) == (20, 25)
    with pytest.raises(MekoError, match="unknown_argument page"):
        meko.call("memory_get_all", conversation_id="c", datapack_id=pack, page=2)


def test_a_record_counts_only_once_it_is_in_the_patients_conversation(meko):
    g = gate(meko)
    witness, eeg = rule_out(g)

    class Breaks:
        def call(self, tool, **a):
            if tool == "conversation_add_message":
                raise MekoError(tool, "unreachable")
            return meko.call(tool, **a)
    g._meko = Breaks()
    with pytest.raises(MekoError):
        g.rule(DR, "P1", "epilepsy", "confirmed", "2026-03-01")
    assert g.record("P1", "epilepsy", "x").status == gate(meko).record("P1", "epilepsy", "x").status == "ruled_out"


def test_an_order_waits_while_evidence_against_the_diagnosis_is_unread(meko):
    g = gate(meko)
    witness = g.file("neuro", doc("witness_account", "arms jerked"))
    g.propose("neuro", "P1", "epilepsy", "probable", [witness], "2026-01-01")
    assert g.check_order("pharmacy", "P1", "epilepsy", "drug")["outcome"] == "supported"
    g.file("neuro", doc("video_eeg_not_epileptic", "event captured"))
    assert g.check_order("pharmacy", "P1", "epilepsy", "drug")["outcome"] == "ask_first"


def test_an_emergency_never_waits(meko):
    g = gate(meko)
    rule_out(g)
    assert g.check_order("er", "P1", "epilepsy", "drug", emergency=True)["outcome"] == "go_ahead_emergency"


def test_only_hearsay_stops_the_order():
    ends = {mode: run(mode)[-1] for mode in ("hearsay", "votes", "alone")}
    assert {m: e["outcome"] for m, e in ends.items()} == {
        "hearsay": "ask_first", "votes": "supported", "alone": "supported"}
    assert ends["hearsay"]["status"] == "ruled_out"


def test_the_demo_can_run_twice_on_the_same_memory(meko):
    run("hearsay", meko)
    assert run("hearsay", meko)[-1]["outcome"] == "ask_first"


# ---- the hosted client, against a server that speaks MCP over HTTP ----------

def hosted(backend, *, stream, seen=None, first_error=None):
    errors = [first_error] if first_error else []

    def answer(request):
        body = json.loads(request.content)
        if seen is not None:
            seen.append((request.headers, body))
        if "id" not in body:
            return httpx.Response(202)
        if body["method"] == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {}}
        else:
            try:
                out = errors.pop() if errors else backend.call(body["params"]["name"], **body["params"]["arguments"])
            except MekoError as e:
                out = {"error": e.code, "detail": str(e)}
            text = json.dumps(out)
            result = {"content": [{"type": "text", "text": text}], "structuredContent": {"result": text}}
        message = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result})
        if stream:
            return httpx.Response(200, text=f"event: message\ndata: {message}\n\n",
                                  headers={"content-type": "text/event-stream", "mcp-session-id": "s1"})
        return httpx.Response(200, text=message, headers={"content-type": "application/json"})
    slept = []
    client = HostedMeko("secret", client=httpx.Client(transport=httpx.MockTransport(answer)), sleep=slept.append)
    return client, slept


@pytest.mark.parametrize("stream", [True, False])
def test_the_whole_demo_works_over_mcp(meko, stream):
    seen = []
    client, _ = hosted(meko, stream=stream, seen=seen)
    assert run("hearsay", client) == run("hearsay")
    headers = seen[-1][0]
    assert headers["authorization"] == "Bearer secret" and headers["user-agent"] == "meko-mcp-installer/1.0"
    assert headers.get("mcp-session-id") == ("s1" if stream else None)


def test_waits_when_meko_says_slow_down(meko):
    client, slept = hosted(meko, stream=True, first_error={"error": "PAT_RATE_LIMITED", "detail": "retry after 7s"})
    assert client.call("datapack_search", name="x")["datapacks"] == [] and slept == [8]


def test_errors_are_raised_not_returned(meko):
    client, _ = hosted(meko, stream=True)
    with pytest.raises(MekoError, match="datapack_access_denied"):
        client.call("context_search", query="x", conversation_id="c", datapack_id="nope")


@pytest.mark.parametrize("fails", ["no network", "times out", "error page"])
@pytest.mark.parametrize("already_open", [True, False])
def test_an_order_is_still_answered_when_meko_cannot_be_reached(meko, fails, already_open):
    working, _ = hosted(meko, stream=True)
    client = HostedMeko("secret", client=working._http)

    def broken(request):
        if fails == "error page":
            return httpx.Response(200, text="<html>Bad gateway</html>")
        raise (httpx.ConnectError if fails == "no network" else httpx.ReadTimeout)(fails)
    g = gate(client)
    if already_open:
        rule_out(g)
    client._http = httpx.Client(transport=httpx.MockTransport(broken))
    for emergency, outcome in ((False, "ask_first"), (True, "go_ahead_emergency")):
        got = g.check_order("er", "P1", "epilepsy", "drug", emergency=emergency)
        assert got["outcome"] == outcome and "couldn't be read" in got["reason"] and not got["logged"]
