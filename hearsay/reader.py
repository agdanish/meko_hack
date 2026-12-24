"""Turns a sentence in a note into a proposed status.

A small word-matcher, used so that the demo gives the same result every time and
needs no AI key. An AI model can replace `read` without touching the rule: whatever
it extracts still has to get past rules.judge.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .rules import CONFIRMED, POSSIBLE, PROBABLE, RULED_OUT


class UnreadableNote(RuntimeError):
    """A reader gave no usable answer about a note. Never treated as a status."""


class ReaderDown(RuntimeError):
    """An AI reader can't be reached at all: no key, no credit, no network."""


TERMS = {"epilepsy": r"epilep(?:sy|tic)|seizures?(?: disorder)?",
         "penicillin allergy": r"(?:penicillin|amoxicillin|pen)[ -]allerg(?:y|ic)|allerg(?:y|ic) to (?:penicillin|amoxicillin)"}
DENIALS = {"penicillin allergy": re.compile(r"\bNKDA\b|\bno known (?:drug )?allerg(?:y|ies)\b", re.I)}
FAMILY = re.compile(r"\b(family history|FHx?|mother|father|sister|brother|aunt|uncle|cousin|son|daughter)\b", re.I)
NEGATED = (r"\b(?:no|not|denies|denied|without|never had|ruled out|excludes?d?|negative for|absence of|free of|"
           r"(?:is|was|are|were|does|do|did|has|have|had|ca)n't)\b(?:\s+[\w-]+){{0,4}}\s+(?:{t})"
           r"|\bnon-?\s?(?:{t})|(?:{t})\s+(?:has been |was |is )?(?:ruled out|excluded)")
UNSURE = re.compile(
    r"\?|\b(?:possible|possibly|query|queried|querying|suspected|suspicion|suspect|may|might|could|perhaps|maybe|consider|"
    r"unclear|versus|vs|rule out|r/o|to exclude|(?:cannot|can't|not) (?:be )?excluded?|differential|provisional|working|pending|"
    r"doubt\w*|unlikely|improbable|less likely|than|instead of|mistaken for|mimic\w*|resembl\w*|"
    r"(?:not|\w*n't) (?:\w+ )?(?:think|thought|believe\w*|feel|convinced|sure|certain|clear|typical|fit)|unconvinced|unsure|"
    r"uncertain|questionable|in question|question of|whether|is there|joke\w*|called|told|reported|says?|seems?|appears?|"
    r"presum\w*|assum\w*|supposed\w*|alleged\w*|"
    r"(?:not|never|\w*n't) (?:\w+ )?(?:proven|proved|confirmed|established|shown|diagnosed|verified)|unproven|unconfirmed|unverified|"
    r"nothing to|little to|against|wrong|wrongly|in error|by mistake|incorrect\w*|mislabel\w*|misdiagnos\w*|"
    r"await\w*|(?:assess\w*|evaluat\w*|investigat\w*|screen\w*|test\w*|work-?up|monitor\w*) (?:for|of|to)|"
    r"if (?:this|it|that|he|she|they)|worr\w*|concern\w*|risk of|in case of|afraid)\b|-like\b", re.I)
# A later sentence can take the diagnosis back without naming it: "Labelled epileptic. I doubt it."
TAKEN_BACK = re.compile(r"\b(?:doubt\w*|unlikely|unconvinced|unsure|questionable|unproven|wrong|in error|mistake\w*|incorrect|"
                        r"(?:not|never|\w*n't) (?:\w+ )?(?:convinced|sure|certain|proven|confirmed|established|agree|think|believe))\b", re.I)
# The ways a note states something as plain fact. People have endless ways to express doubt, so a sentence that
# matches none of these counts as "possible": the word matcher should be too cautious, not too sure.
STATED = (r"\b(?:known|has|have|had|having|history of|hx of|h/o|pmhx?|diagnos(?:is|ed)|admitted|with|due to|from|suffers?|"
          r"treated for|treatment for|established|confirmed|proven|definite(?:ly)?|clear(?:ly)?|longstanding|witnessed|after|"
          r"is|was|are|were)\b[\s:,;-]*(?:[\w-]+\s+){{0,3}}(?:{t})"
          r"(?!\s+(?:clinic|charity|leaflet|nurse|service|team|letter|label|diagnosis)\b)"
          r"|(?:^|[,;:/(]\s*)(?:(?:an?|the|his|her|another|first|second|third|new|recurrent|generali[sz]ed|tonic-clonic|focal|"
          r"active|chronic|longstanding|nocturnal|brief|epileptic|childhood|juvenile|absence|sleep-related|temporal|lobe|"
          r"post-traumatic)\s+)*(?:{t})"
          r"(?:\s*$|\s*[.!,;:)]|\s+(?:after|during|while|since|today|again|at|in|this|with|and|for|confirmed|diagnosed|proven|"
          r"disorder|witnessed|is (?:known|confirmed|established|well controlled|on the problem list))\b)")
LIKELY = re.compile(r"\b(probable|probably|likely|consistent with|suggestive of)\b", re.I)


@dataclass(frozen=True)
class View:
    """What an agent puts forward about a note, once it has recalled what others know."""
    said: str | None
    because: str = ""
    used: tuple[str, ...] = ()      # the recalled memories that mattered


def decide(reader, agent: str, text: str, topic: str, caution: str, recalled: list[dict], before: str | None) -> View:
    """One agent's view. An AI reader weighs the memories itself.

    The word matcher can't: it reports what the note says, and flags a recalled ruling that disagrees.
    `before` is what this agent last said. A note that names no diagnosis is new evidence for that.
    """
    if hasattr(reader, "decide"):
        view = reader.decide(agent, text, topic, caution, recalled)
    else:
        said, view = reader(text, topic, caution), None
        rulings = [m for m in recalled if m["type"] == "ruling" and m["topic"] == topic]
        last = max(rulings, key=lambda m: m["seq"], default=None)
        if said and last and last["status"] in (RULED_OUT, CONFIRMED) and (said == RULED_OUT) != (last["status"] == RULED_OUT):
            view = View(said, f"This is what the note says. It disagrees with {last['by']}'s ruling.", (last["id"],))
        view = view or View(said)
    if view.said is None and before:
        return View(before, "The note names no diagnosis, so the agent kept its earlier view.")
    return view


def read(text: str, topic: str = "epilepsy", caution: str = "") -> str | None:
    """The status this text asserts about the patient, or None if it says nothing.

    When sentences disagree, the last one wins: conclusions come at the end of a note. Where the
    wording leaves room for doubt it returns the weaker status, so its mistakes should be too cautious.
    `caution` is for readers that can use advice; a word-matcher can't.
    """
    term, found = TERMS[topic], None
    text = text.replace("\u2019", "'")
    for sentence in re.split(r"(?:(?<=[.!;\n])|(?<=\w\?))\s+", text):
        if topic in DENIALS and DENIALS[topic].search(sentence):
            found = RULED_OUT
            continue
        named = re.search(rf"\b(?:non-?)?(?:{term})\b", sentence, re.I)
        if not named and found in (PROBABLE, CONFIRMED) and TAKEN_BACK.search(sentence):
            found = POSSIBLE
        if not named or FAMILY.search(sentence):
            continue
        # "Cannot exclude" and "rule out seizure" are doubts, not denials, so they are read first.
        if UNSURE.search(sentence):
            found = POSSIBLE
        elif re.search(NEGATED.format(t=term), sentence, re.I):
            found = RULED_OUT
        elif LIKELY.search(sentence):
            found = PROBABLE
        elif re.search(STATED.format(t=term), sentence, re.I):
            found = CONFIRMED
        else:
            found = POSSIBLE        # named, but not plainly stated
    return found

