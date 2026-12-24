"""Which agents may see what about a patient. The gateway applies this. Meko itself doesn't know about it.

An agent gives its own name and nothing proves it, so this limits honest agents and misplaced ones. It
doesn't stop someone who lies about which agent they are.
"""
FULL, LIMITED, NONE = "full", "limited", "none"
AGENTS = {"intake": FULL, "emergency": FULL, "neurology": FULL, "allergy": FULL, "discharge": FULL,
          "pharmacy": LIMITED, "billing": NONE}
MEANS = {
    FULL: "Everything on file: documents, other agents' claims, rulings and lessons",
    LIMITED: "The status, clinicians' rulings and lessons. Not other agents' claims or the documents on file",
    NONE: "Nothing about any patient. Each try is refused and written down",
}


def level(agent: str) -> str:
    """An agent nobody has listed gets the limited view."""
    return AGENTS.get(agent.strip().casefold(), LIMITED)
