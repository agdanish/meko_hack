"""The same promises, kept by a real Meko. Skipped unless you point it at one:

    MEKO_TEST_URL=http://127.0.0.1:7777/mcp MEKO_TEST_KEY="$(meko token)" python -m pytest tests/test_real_meko.py

Each test makes its own datapack and leaves it there. On Meko Cloud this uses some of your allowance.
"""
import os
import uuid

import pytest

from hearsay import scenario
from hearsay.attack import attack
from hearsay.demo import fill, run
from hearsay.gateway import Document, Gateway
from hearsay.meko import HostedMeko

URL, KEY, DR = os.getenv("MEKO_TEST_URL"), os.getenv("MEKO_TEST_KEY", ""), scenario.CLINICIAN
pytestmark = pytest.mark.skipif(not URL, reason="MEKO_TEST_URL isn't set")


@pytest.fixture
def pack():
    return f"hearsay-test-{uuid.uuid4().hex[:8]}"


def gate(pack):
    return Gateway(HostedMeko(KEY, URL), pack, "test-key", {DR})


def essence(steps):
    return [(s["agent"], s["outcome"], s["status"]) for s in steps]


def test_an_overconfident_agent_gets_the_same_answers_as_offline(pack):
    assert attack(HostedMeko(KEY, URL), "test-key", pack) == attack()


def test_pharmacy_gets_no_claims_and_billing_is_refused(pack):
    g = gate(pack)
    fill(g, {"P-014": scenario.WARD["P-014"]})
    assert {m["type"] for m in g.recall("neurology", "P-014", "epilepsy")["found"]} >= {"claim"}
    assert not [m for m in g.recall("pharmacy", "P-014", "epilepsy")["found"] if m["type"] == "claim"]
    with pytest.raises(PermissionError):
        g.recall("billing", "P-014", "epilepsy")
    assert [m["by"] for m in gate(pack).memories() if m["type"] == "refusal"] == ["billing"]


def test_the_demo_gives_the_same_answers_as_offline_however_often_it_runs(pack):
    assert essence(run("hearsay", HostedMeko(KEY, URL), "test-key", pack)) == essence(run("hearsay"))
    for _ in range(3):
        last = run("hearsay", HostedMeko(KEY, URL), "test-key", pack)[-1]
        assert (last["outcome"], last["status"]) == ("ask_first", "ruled_out")


def test_every_patient_is_there_for_a_new_process(pack):
    fill(gate(pack), scenario.WARD)
    ward = gate(pack).ward(DR)
    assert {p["patient"] for p in ward["waiting"] + ward["settled"]} == set(scenario.WARD)
    assert len(ward["waiting"]) == 4 and len(ward["settled"]) == 2 and len(ward["lessons"]) == 1
    assert "no seizure activity" in next(p for p in ward["waiting"] if p["patient"] == "P-014")["evidence"][-1]["text"]


def test_a_long_record_is_read_whole(pack):
    g = gate(pack)
    for i in range(105):
        g.file("er", Document("P1", "epilepsy", "impression", "2026-01-01", "Note", "someone", f"note {i}"))
    assert len(gate(pack).record("P1", "epilepsy", "x").evidence) == 105


def test_two_gateways_writing_in_turn_see_each_other(pack):
    a, b = gate(pack), gate(pack)
    ids = [g.file("er", Document("P1", "epilepsy", "video_eeg_not_epileptic", "2026-01-01", "EEG", "lab", str(g is a)))
           for g in (a, b)]
    assert set(a.record("P1", "epilepsy", "x").evidence) == set(ids)
    b.rule(DR, "P1", "epilepsy", "ruled_out", "2026-01-02")
    assert a.record("P1", "epilepsy", "x").status == "ruled_out"
    assert any("marked epilepsy ruled out" in n for n in a.recall("discharge", "P1", "epilepsy ruled out")["notes"])
