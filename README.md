# Hearsay

**A guess can't become a fact without evidence, and a diagnosis that was ruled out can't quietly come back.**

Built for ContextCon (Patient Context, Governed) on [Meko](https://mekodata.ai).

> Invented patients only. Not for clinical use. The evidence rules are illustrative and no clinician has checked them yet.

## The problem

A triage doctor writes "possible seizure?". The next summary says "seizure". The referral says "epilepsy". Three
records now agree, but there was only ever one guess. When a test later rules epilepsy out, an old problem list can
bring the label back.

A 2016 study presented to the American Epilepsy Society followed 100 patients whose events were shown not to be
epileptic and whose records were corrected. In 32 of them, [later notes called the events seizures
again](https://aesnet.org/abstractslisting/misdiagnosis-perseveration-facilitated-by-the-emr--nonepileptic-spells--reverting-to-seizures).

## What it does

Agents reach shared memory only through a gateway, which applies one rule: **a claim can't be stronger than the
evidence cited for it.**

- Letters, summaries and problem lists that repeat an earlier note count as no evidence.
- Only a clinician can confirm a diagnosis or rule it out.
- A ruling stands until evidence that the clinician hasn't seen arrives. Then Hearsay asks for a clinician again.
- Drug orders are never vetoed. Hearsay says "ask first", and in an emergency it doesn't wait even for that.

## See it

Needs Python 3.11 or newer. No account or API key.

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python -m hearsay serve              # then open http://127.0.0.1:8000
.venv/bin/python -m hearsay demo               # the same thing in the terminal
.venv/bin/python -m pytest
```

The same notes reach the same agents three times:

| | How a claim is accepted | The drug order at the end |
|---|---|---|
| **Hearsay** | By its evidence, through shared memory | Asks the prescriber first |
| **Two agents agree** | By majority, through shared memory | Goes ahead |
| **No shared memory** | By its evidence, but each agent remembers alone | Goes ahead |

This is one scripted case that shows how the rule behaves. It isn't a measurement of accuracy.

## Run it on Meko

```sh
cp .env.example .env        # add your Meko API key and a long random signing key
.venv/bin/python -m hearsay demo --live
```

It prints how many Meko calls it used. The free plan's allowance doesn't renew, so use the offline demo for
everyday work. To use a Meko you run yourself, set `MEKO_URL`.

**Not tried yet:** the live mode is tested against a simulated MCP server, not a real Meko account.

## How it uses Meko

| Meko feature | What Hearsay keeps there |
|---|---|
| Artifacts | Each original document. Its content hash is its evidence id, so a copy sent again isn't new evidence. |
| Memories | Every claim, with its evidence and what the agent had already read |
| Collective memory (`memory_promote`) | Clinicians' rulings, so that every agent sees them |
| Memory search | What each agent recalls before it acts |
| Conversations | Each decision and its reason, for Meko's decision traces |

Hearsay has no database of its own. A gateway started months later knows about a ruling only because Meko does.

Each record is signed, because Meko also creates memories from conversations and those must not count as claims.

## The code

| File | |
|---|---|
| `hearsay/rules.py` | The certainty rule and the evidence table. Plain code, no AI. |
| `hearsay/gateway.py` | The only door to Meko |
| `hearsay/meko.py` | Hosted Meko over MCP, and the offline stand-in |
| `hearsay/reader.py` | Reads a status from a sentence |
| `hearsay/scenario.py`, `demo.py` | The invented patient and the three-way comparison |

## Limits today

- One question only: was a collapse epileptic or not? A single seizure isn't the same as epilepsy, and the two share one label here.
- The agents follow a script, and notes are read by word matching rather than an AI model.
- Each document's type (witness account, video-EEG and so on) is given, not detected.
- Clinicians are checked against a list of names. There is no login.
- Two rulings made at the same moment could get the same number.

The page uses Atkinson Hyperlegible, under the SIL Open Font License.
