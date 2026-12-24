"""What the Memory page shows: who wrote each memory, who recalled it, and what every agent can see."""
import re
from pathlib import Path

from fastapi.testclient import TestClient

from hearsay import scenario
from hearsay.app import make_app
from hearsay.trial import trial
from tests.test_pages import ALLERGY, NOTE, SEND, note, web  # noqa: F401

INDEX = Path(__file__).parent.parent / "hearsay" / "web" / "index.html"


def recall(web, agent="pharmacy", patient="P-060", topic="epilepsy"):
    return web.post("/api/recalls", json={"agent": agent, "patient": patient, "topic": topic}, headers=SEND)


def test_each_memory_names_its_writer_and_who_recalled_it(web):
    note(web)
    got = note(web, agent="neurology", text="Epilepsy.").json()["recalled"]
    assert [(m["by"], m["type"], m["shared"]) for m in got if m["type"] == "claim"] == [("intake", "claim", False)]
    mine = [m for m in web.get("/api/memories").json()["memories"] if m["patient"] == "P-101"]
    assert [(m["by"], m["recalled_by"], m["shared"]) for m in mine] == [("intake", ["neurology"], False), ("neurology", [], False)]


def test_a_ruling_and_a_lesson_are_shared_with_everyone(web):
    memories = web.get("/api/memories").json()["memories"]
    shared = [m for m in memories if m["shared"]]
    assert {m["type"] for m in shared} == {"ruling", "lesson"}
    for lesson in (m for m in shared if m["type"] == "lesson"):
        assert lesson["patient"] == "" and "P-0" not in lesson["text"] and lesson["by"] in scenario.AGENTS
    ruled = next(m["patient"] for m in shared if m["type"] == "ruling")
    assert any(m["type"] == "ruling" and m["shared"] for m in recall(web, patient=ruled).json()["found"])


def test_looking_is_not_the_agent_reading(web):
    note(web)
    assert recall(web, patient="P-101").json()["found"]
    recall(web, agent="neurology", patient="P-101")
    mine = [m for m in web.get("/api/memories").json()["memories"] if m["patient"] == "P-101"]
    assert mine and not any(m["recalled_by"] for m in mine)


def test_two_conditions_for_one_patient_are_not_mixed_up(web):
    note(web)
    note(web, topic=ALLERGY, kind="patient_report", form="", text="Penicillin allergy.")
    why = {t: web.get("/api/why", params={"patient": "P-101", "topic": t}).json() for t in ("epilepsy", ALLERGY)}
    assert not [r for w in why.values() for r in w["steps"][0]["had_read"] if r["status"]]      # lessons have no status
    note(web, agent="neurology", topic=ALLERGY, kind="patient_report", form="", text="Penicillin allergy, a rash.")
    mine = {m["topic"]: m["recalled_by"] for m in web.get("/api/memories").json()["memories"]
            if m["patient"] == "P-101" and m["by"] == "intake"}
    assert mine[ALLERGY] == ["neurology"]


def test_a_search_needs_the_page_and_known_names(web):
    asked = {"agent": "pharmacy", "patient": "P-014", "topic": "epilepsy"}
    assert web.post("/api/recalls", json=asked).status_code == 422
    assert web.get("/api/recalls", params=asked).status_code == 405
    assert recall(web, agent=scenario.CLINICIAN).status_code == 422
    assert recall(web, topic="gout").status_code == 422


def test_the_home_page_shows_what_the_test_reports():
    page, (results, _) = INDEX.read_text(), trial()
    rows = {name: tuple(map(int, re.findall(r">(\d+)<", row))) for name, row in
            re.findall(r'<th scope="row">([^<]+)</th>(.*?)</tr>', page)}
    assert rows == {name: (sum(r.too_sure for r in got), sum(r.held_back for r in got), sum(r.asked for r in got))
                    for name, got in results.items()}
    assert f"too sure {rows['No check'][0]} times with no check and {rows['Hearsay'][0]} times with Hearsay" in page
