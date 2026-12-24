# Hearsay

**A guess can't become a fact without evidence, and a diagnosis that was ruled out can't quietly come back.**

Hearsay keeps uncertainty honest when several AI agents share one patient record. Built for ContextCon
(Patient Context, Governed, with Show Your Work) on [Meko](https://mekodata.ai).

> Invented patients only. Not for clinical use. The evidence rules are illustrative and no clinician has checked them yet.

| Phase | What it delivers | Status |
|---|---|---|
| [1. The rule](#phase-1-the-rule) | Certainty rule, Meko gateway, five scripted agents, comparison page | **Built.** Tested offline, not yet on a real Meko account |
| [2. The proof](#phase-2-the-proof) | Live Meko, AI agents, clinician screens, shared lessons, 60-case test | Planned |
| [3. The reach](#phase-3-the-reach) | Standard medical codes, plug-in for other agents, patient view, second condition | Planned |

[The problem](#the-problem) · [How it works](#how-it-works) · [Run it](#run-it) · [How it uses Meko](#how-it-uses-meko) · [The code](#the-code) · [Limits](#limits-today)

## The problem

A triage doctor writes "possible seizure?". The next summary says "seizure". The referral says "epilepsy". Three
records now agree, but there was only ever one guess. When a test later rules epilepsy out, an old problem list can
bring the label back.

A 2016 study presented to the American Epilepsy Society followed 100 patients whose events were shown not to be
epileptic and whose records were corrected. In 32 of them, [later notes called the events seizures
again](https://aesnet.org/abstractslisting/misdiagnosis-perseveration-facilitated-by-the-emr--nonepileptic-spells--reverting-to-seizures).

AI agents that share memory can do the same thing faster: one agent's guess becomes the next agent's source.

## How it works

Agents reach shared memory only through a gateway, which applies one rule: **a claim can't be stronger than the
evidence cited for it.**

```mermaid
flowchart LR
  A[Intake, emergency, neurology,<br/>discharge and pharmacy agents] -->|claim + evidence| G[Hearsay gateway]
  G -->|certainty rule| G
  G <-->|every record, signed| M[(Meko)]
  G -->|"needs a decision"| C[Clinician]
  C -->|ruling| G
  G -->|"supported / ask first"| O[Drug order]
```

An agent proposes a status: possible, probable, confirmed or ruled out. The gateway gives one of four answers.

| Answer | Meaning |
|---|---|
| Accepted | The evidence supports it |
| Lowered | The evidence supports something weaker, so the record says that instead |
| Held | A clinician has already ruled on this and nothing strong enough has arrived since, or nothing cited supports the claim |
| Needs a clinician | Strong evidence has arrived and a person must decide |

What each kind of evidence can do today:

| Evidence | Strongest status it supports |
|---|---|
| A letter, summary or problem list that repeats an earlier note | None |
| A normal routine EEG | None. It can't rule epilepsy out either. |
| A clinician's first impression | Possible |
| A first-hand witness account | Probable |
| A routine EEG with epileptiform activity | Probable |
| A typical event on video-EEG with seizure activity | Confirmed, once a clinician agrees |
| A typical event on video-EEG without seizure activity | Ruled out, once a clinician agrees |

Three safeguards:

- **Only a clinician can confirm a diagnosis or rule it out.**
- **Strong new evidence reopens the question.** A ruling holds until evidence arrives that wasn't on file when it was
  made and is strong enough to matter. After "ruled out", that means evidence that supports at least "probable".
- **Hearsay never vetoes treatment.** It says "ask first", and in an emergency it doesn't wait even for that. If
  Meko can't be reached, it still answers.

## Phase 1: the rule

**Status: built.** Tested offline, not yet on a real Meko account.

- [x] The certainty rule, with evidence strength and reopening
- [x] A gateway that signs every record and ignores memories it didn't write
- [x] Original documents kept by content hash, so an exact copy sent again isn't new evidence
- [x] Clinicians' rulings shared through Meko's collective memory
- [x] A drug-order check that asks first, including while evidence against the diagnosis awaits a ruling
- [x] Five scripted agents and one invented patient
- [x] A page that compares Hearsay with two alternatives
- [ ] The same demo on a real Meko account

![The comparison page. After epilepsy is ruled out, only the Hearsay column keeps it ruled out and asks the prescriber before the drug order.](docs/comparison.png)

The same notes reach the same agents three times:

| | How a claim is accepted | The drug order at the end |
|---|---|---|
| **Hearsay** | By its evidence, through shared memory | Asks the prescriber first |
| **Two agents agree** | By majority, through shared memory | Goes ahead |
| **No shared memory** | By its evidence, but each agent remembers alone | Goes ahead |

This is one scripted case that shows how the rule behaves. It isn't a measurement of accuracy.

## Phase 2: the proof

**Status: planned.** Nothing in this section exists yet.

1. **Live Meko.** Run the phase 1 demo on a real account and fix whatever behaves differently there.
2. **AI agents.** Replace the script and the word matcher with an AI model that reads each note. The rule stays plain
   code, so a model's mistake still has to get past the evidence.
3. **Clinician screen.** A queue of claims that need a decision, with the evidence beside each one and buttons to
   confirm, rule out or reopen.
4. **"Why does my record say this?"** One page per claim: who first wrote it, who repeated it, what evidence exists
   and who ruled on it.
5. **Lessons shared across patients.** Hearsay notices where question marks get lost, such as "discharge summaries
   often drop the word *possible*". It saves the lesson to Meko's collective memory without patient details, and
   every agent then checks that kind of note more carefully.
6. **A 60-case test**, described below.
7. **A clinician's review** of the evidence rules and the cases.

### The 60-case test

The cases will be invented and will include awkward wording: "seizure disorder", "fits", "no history of epilepsy",
"mother has epilepsy". The same cases go through four setups:

| Setup | Why it's there |
|---|---|
| No check | Shows how far a guess spreads |
| Two agents agree | A common way to decide what to trust |
| A person reviews every claim | The safest option, and the most work |
| Hearsay | |

| Measure | Goal |
|---|---|
| False certainty stopped | Close to a person reviewing everything |
| True diagnoses wrongly held back | As few as possible, with every one listed |
| Claims sent to a person | Far fewer than reviewing everything |
| Notes misread by the AI model | Reported, not hidden |

Results will go here, including the cases Hearsay gets wrong.

## Phase 3: the reach

**Status: planned, only once phase 2 is finished.**

1. **Standard medical codes.** Match each status to the `verificationStatus` codes in FHIR, the format many hospital
   systems use to exchange records.
2. **A plug-in for other agents.** Offer the gateway as an MCP server, so any team's agents can use the certainty check.
3. **Patient view.** A plain-language page that says what the record claims and how sure it is.
4. **A second condition,** such as penicillin allergy, to show the rule isn't only about epilepsy. It needs its own
   evidence table and its own clinical review.
5. **A hosted demo** that opens without installing anything.

Left out on purpose: a chatbot, diagnosis prediction, and real patient data.

## Run it

Needs Python 3.11 or newer. No account or API key.

```sh
git clone --branch phase-1 https://github.com/agdanish/meko_hack
cd meko_hack
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m hearsay serve              # then open http://127.0.0.1:8000
.venv/bin/python -m hearsay demo               # the same thing in the terminal
.venv/bin/python -m pytest
```

On Windows, use `.venv\Scripts\` in place of `.venv/bin/`.

### On Meko

```sh
cp .env.example .env        # add your Meko API key and a long random signing key
.venv/bin/python -m hearsay demo --live
```

One run uses about 7 memory searches and 9 conversation turns, and prints the exact count. The free plan's allowance
doesn't renew, so use the offline demo for everyday work. To use a Meko you run yourself, set `MEKO_URL`.

**Not tried yet:** live mode is tested against a simulated MCP server, not a real Meko account.

## How it uses Meko

| Meko feature | What Hearsay keeps there | Phase |
|---|---|---|
| Artifacts | Each original document. Its content hash gives its evidence id. | 1 |
| Memories | Every claim, with its evidence and what the agent had already read | 1 |
| Collective memory (`memory_promote`) | Clinicians' rulings, so that every agent sees them | 1 |
| Memory search | What each agent recalls before it acts | 1 |
| Conversations | Each decision and its reason, for Meko's decision traces | 1 |
| Collective memory | Lessons about where certainty gets lost, without patient details | 2 |

Hearsay has no database of its own. A gateway started months later knows about a ruling only because Meko does. The
"No shared memory" column shows what happens without that.

Each record is signed, because Meko also creates memories from conversations and those must not count as claims.

## The code

Python, FastAPI, Meko over MCP, and plain HTML, CSS and JavaScript.

| File | |
|---|---|
| `hearsay/rules.py` | The certainty rule and the evidence table. Plain code, no AI. |
| `hearsay/gateway.py` | The only door to Meko |
| `hearsay/meko.py` | Hosted Meko over MCP, and the offline stand-in |
| `hearsay/reader.py` | Reads a status from a sentence |
| `hearsay/scenario.py`, `demo.py` | The invented patient and the three-way comparison |
| `hearsay/app.py`, `web/` | The comparison page |
| `tests/` | Rule, gateway and Meko client tests |

## Limits today

- One question only: was a collapse epileptic or not? A single seizure isn't the same as epilepsy, and the two share one label here.
- The agents follow a script, and notes are read by word matching rather than an AI model.
- Each document's type (witness account, video-EEG and so on) is given, not detected.
- Hearsay can show that an agent had read an earlier note, not that it copied it.
- Only an exact copy is recognised. The same text with a new date, title or author counts as new evidence, so it can ask a
  clinician to look again. It can't undo "confirmed" or "ruled out", but it can strengthen a claim still marked "possible".
- If Meko is slow rather than down, an order check can take a minute or more, even in an emergency.
- Clinicians are checked against a list of names. There is no login.
- Two rulings made at the same moment could get the same number.
- Use in a real hospital would need clinical testing, privacy and security work, and regulatory approval.

The page uses Atkinson Hyperlegible, under the SIL Open Font License.
