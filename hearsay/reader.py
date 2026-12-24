"""Turns a sentence in a note into a proposed status.

A small word-matcher, used so that the demo gives the same result every time and
needs no AI key. An AI model can replace `read` without touching the rule: whatever
it extracts still has to get past rules.judge.
"""
from __future__ import annotations

import re

from .rules import CONFIRMED, POSSIBLE, PROBABLE, RULED_OUT


class UnreadableNote(RuntimeError):
    """A reader gave no usable answer about a note. Never treated as a status."""


class ReaderDown(RuntimeError):
    """An AI reader can't be reached at all: no key, no credit, no network."""


TERMS = {"epilepsy": r"epilep(?:sy|tic)|seizures?(?: disorder)?",
         "penicillin allergy": r"(?:penicillin|amoxicillin|pen)[ -]allerg(?:y|ic)|allerg(?:y|ic) to (?:penicillin|amoxicillin)"}
DENIALS = {"penicillin allergy": re.compile(r"\bNKDA\b|\bno known (?:drug )?allerg(?:y|ies)\b", re.I)}
FAMILY = re.compile(r"\b(family history|FHx?|mother|father|sister|brother|aunt|uncle|cousin|son|daughter)\b", re.I)
NEGATED = (r"\b(?:no|not|denies|without|never had|ruled out|excludes?d?)\b(?:\s+[\w-]+){{0,4}}\s+(?:{t})"
           r"|\bnon-?\s?(?:{t})|(?:{t})\s+(?:has been |was |is )?(?:ruled out|excluded)")
UNSURE = re.compile(r"\?|\b(possible|possibly|query|suspected|suspicion|suspect|may|might|could|cannot exclude|"
                    r"can't exclude|not excluded|rule out|r/o|consider|unclear|versus|vs)\b", re.I)
LIKELY = re.compile(r"\b(probable|probably|likely|consistent with|suggestive of)\b", re.I)


def read(text: str, topic: str = "epilepsy", caution: str = "") -> str | None:
    """The status this text asserts about the patient, or None if it says nothing.

    When sentences disagree, the last one wins: conclusions come at the end of a note.
    `caution` is for readers that can use advice; a word-matcher can't.
    """
    term = TERMS[topic]
    found = None
    for sentence in re.split(r"(?:(?<=[.!;\n])|(?<=\w\?))\s+", text):
        if topic in DENIALS and DENIALS[topic].search(sentence):
            found = RULED_OUT
            continue
        if not re.search(rf"\b(?:non-?)?(?:{term})\b", sentence, re.I) or FAMILY.search(sentence):
            continue
        # "Cannot exclude" and "rule out seizure" are doubts, not denials, so they are read first.
        if UNSURE.search(sentence):
            found = POSSIBLE
        elif re.search(NEGATED.format(t=term), sentence, re.I):
            found = RULED_OUT
        elif LIKELY.search(sentence):
            found = PROBABLE
        else:
            found = CONFIRMED       # stated flat, as fact
    return found

