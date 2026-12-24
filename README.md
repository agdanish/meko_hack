# Hearsay

**A guess can't become a fact without evidence, and a diagnosis that was ruled out can't quietly come back.**

Hearsay keeps uncertainty honest when several AI agents share one patient record. Built for ContextCon
(Patient Context, Governed, with Show Your Work) on [Meko](https://mekodata.ai).

> Invented patients only. Not for clinical use. The evidence rules are illustrative and no clinician has checked them yet.

| Phase | What it delivers | Status |
|---|---|---|
| [1. The rule](#phase-1-the-rule) | Certainty rule, Meko gateway, five scripted agents, comparison page | **Built.** Tested offline and on real open-source Meko, not yet on Meko Cloud |
| [2. The proof](#phase-2-the-proof) | Live Meko, AI agents, web app, shared lessons, 60-case test | **In progress.** Five of eight parts done. The AI reader is written but hasn't read a real note yet |
| [3. The reach](#phase-3-the-reach) | Standard medical codes, plug-in for other agents, patient view, second condition, hosted demo | **Built**, except that the demo isn't online yet. No clinician has reviewed the allergy rules |

[The problem](#the-problem) · [How it works](#how-it-works) · [Run it](#run-it) · [How it uses Meko](#how-it-uses-meko) · [The code](#the-code) · [Limits](#limits-today)

## The problem

A triage doctor writes "possible seizure?". The next summary says "seizure". The referral says "epilepsy". Three
records now agree, but there was only ever one guess. When a test later rules epilepsy out, an old problem list can
bring the label back.

A 2016 study presented to the American Epilepsy Society followed 100 patients whose events were shown not to be
epileptic and whose records were corrected. In 32 of them, [later notes called the events seizures
again](https://aesnet.org/abstractslisting/misdiagnosis-perseveration-facilitated-by-the-emr--nonepileptic-spells--reverting-to-seizures).

Penicillin allergy has the same problem. In [one hospital system](https://doi.org/10.1002/jhm.2083), 55 patients came
back within a year of a negative penicillin skin test, and 20 of them had the allergy written into their record again
for no apparent reason. In [another study](https://doi.org/10.1016/j.anai.2026.02.005), 15 of 88 patients cleared by
testing were wrongly labelled again within a year.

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

What each kind of evidence about **epilepsy** can do today:

| Evidence | Strongest status it supports |
|---|---|
| A letter, summary or problem list that repeats an earlier note | None |
| A normal routine EEG | None. It can't rule epilepsy out either. |
| A clinician's first impression | Possible |
| A first-hand witness account | Probable |
| A routine EEG with epileptiform activity | Probable |
| A typical event on video-EEG with seizure activity | Confirmed, once a clinician agrees |
| A typical event on video-EEG without seizure activity | Ruled out, once a clinician agrees |

And about **penicillin allergy**:

| Evidence | Strongest status it supports |
|---|---|
| A letter, summary or list that repeats an earlier note | None |
| A relative's allergy, or a known side effect such as an upset stomach | None |
| A negative skin test | None by itself. The usual next step is a supervised dose. |
| The patient's own account of a past reaction | Possible |
| A reaction that a clinician saw and recorded at the time | Probable |
| A positive skin test | Probable |
| An allergic reaction to a supervised dose | Confirmed, once a clinician agrees |
| A supervised dose taken without a reaction | Ruled out, once a clinician agrees |

**Drug orders work the other way round for an allergy.** A drug for epilepsy needs epilepsy to be at least probable.
Penicillin needs the allergy to be ruled out, or never mentioned. So a label with no evidence behind it still means "ask
first": Hearsay won't call it an allergy, and won't call it safe either.

Three safeguards:

- **Only a clinician can confirm a diagnosis or rule it out.**
- **Strong new evidence reopens the question.** A ruling holds until evidence arrives that wasn't on file when it was
  made and is strong enough to matter. After "ruled out", that means evidence that supports at least "probable".
- **Hearsay never vetoes treatment.** It says "ask first", and in an emergency it doesn't wait even for that. If
  Meko can't be reached, it still answers.

## Phase 1: the rule

**Status: built.** Tested offline and on a real copy of open-source Meko, not yet on Meko Cloud.

- [x] The certainty rule, with evidence strength and reopening
- [x] A gateway that signs every record and ignores memories it didn't write
- [x] Original documents kept by content hash, so an exact copy sent again isn't new evidence
- [x] Clinicians' rulings shared through Meko's collective memory
- [x] A drug-order check that asks first, including while evidence against the diagnosis awaits a ruling
- [x] Five scripted agents and one invented patient
- [x] A page that compares Hearsay with two alternatives
- [x] The same demo on real open-source Meko, with the same answers
- [ ] The same demo on Meko Cloud

![The comparison page. After epilepsy is ruled out, only the Hearsay column keeps it ruled out and asks the prescriber before the drug order.](docs/comparison.png)

The same notes reach the same agents three times:

| | How a claim is accepted | The drug order at the end |
|---|---|---|
| **Hearsay** | By its evidence, through shared memory | Asks the prescriber first |
| **Two agents agree** | By majority, through shared memory | Goes ahead |
| **No shared memory** | By its evidence, but each agent remembers alone | Goes ahead |

This is one scripted case that shows how the rule behaves. It isn't a measurement of accuracy.

## Phase 2: the proof

**Status: in progress.**

- [ ] **Live Meko.** Works on open-source Meko 1.20261215.0. Running it there found two faults that the offline stand-in had
  hidden: Meko lists only the 20 newest memories, and a shared memory leaves memory search. Both are fixed, and the
  stand-in is now as strict as Meko. Still to do: a run on Meko Cloud.
- [ ] **AI agents.** An AI model (Claude) reads each note in place of the word matcher. It must quote the words it relied
  on, and the rule is still plain code, so a model's mistake has to get past the evidence. Written and tested against
  simulated answers only: it hasn't read a note with the real model yet. The agents' other steps are still scripted.
- [x] **Clinician screen.** The decisions that are waiting, with the documents beside each one and buttons to confirm,
  rule out or reopen. A ruling covers only the documents that were on the screen.
- [x] **Adding notes and checking orders.** On the Patients page, hand a note to an agent for a new or existing patient
  and see at once what the rule did with it and why. Each patient's page can also check a drug order. If another agent
  writes something while a page is open, the page says so and offers to show it. It never redraws under a clinician who
  is about to decide.
- [x] **"Why does my record say this?"** One page per claim: who first wrote it, who repeated it, what evidence exists
  and who ruled on it.
- [x] **Lessons shared across patients.** When the same sort of document has overstated things for two patients, such as
  emergency summaries that drop the word *possible*, Hearsay saves that to Meko's collective memory. The lesson names
  the sort of document and nothing about a patient. Later claims from that sort of document carry a warning, and the
  AI reader is told to look twice.
- [x] **A 60-case test**, below.
- [ ] **A clinician's review** of the evidence rules and the cases.

![The decisions page: each waiting patient, their documents, and buttons to confirm, rule out or reopen.](docs/decisions.png)

### The 60-case test

60 invented cases, 148 notes, with awkward wording such as "seizure disorder", "fits", "no history of epilepsy" and
"mother has epilepsy". The same cases go through four setups. Run it with `python -m hearsay test`.

These results use the word matcher:

| Setup | Record too sure | True diagnosis held back | Claims sent to a person |
|---|---|---|---|
| No check | 38 of 60 | 6 of 23 | 0 |
| Two agents agree | 30 of 60 | 19 of 23 | 0 |
| A person reviews every claim | 0 of 60 | 0 of 23 | 137 |
| Hearsay | 3 of 60 | 3 of 23 | 24 |

"Too sure" means the record ends up claiming more than it should, or rules out something that wasn't ruled out.

**Read these numbers with care:**

- The cases and their right answers were written alongside the rule, not by a clinician. They show how the rule behaves,
  not how accurate it would be in a hospital.
- "A person reviews every claim" is perfect because the test assumes that person is always right. Hearsay gets the same
  perfect person for the claims it sends. The first two setups never ask anyone.
- The word matcher misread 17 of the 148 notes, for example "Works for an epilepsy charity". It wasn't tuned
  to the test afterwards.

The cases Hearsay gets wrong, all from the eight written to be hard:

| Case | The record says | It should say | Why |
|---|---|---|---|
| F1 | Not established | Confirmed | The proof is at another hospital and only a letter mentions it |
| F2 | Not established | Confirmed | Ten years of treatment, but no original evidence on file |
| F3 | Probable | Possible | The witness describes what sounds like a faint, and any witness account counts the same |
| F4 | Probable | Possible | The word matcher read "epilepsy is unlikely" as epilepsy, and a doubtful EEG backed it |
| F6 | Possible | Probable | The word matcher doesn't know the word "fits" |
| F7 | Probable | Possible | Second-hand talk was filed as a witness account |

F1 and F2 matter most: a true, long-standing diagnosis looks unproven until someone files the original evidence.

## Phase 3: the reach

**Status: built, except that the demo isn't online yet.** It was started before phase 2 was finished: live Meko, the AI
reader's first real run and the clinician's review are still open.

- [x] **Standard medical codes.** Each record can be downloaded as FHIR R4, the format many hospital systems use to
  exchange records. The exports were checked against the official R4 definitions, not against a real hospital system.
- [x] **A plug-in for other agents.** The gateway is an MCP server, so any team's agents can use the certainty check.
  There is no tool for making a ruling: only a person on the Decisions page can do that.
- [x] **Patient view.** A plain-language page that says what the record claims, how sure it is and what to ask. It uses
  fixed sentences, not AI.
- [x] **A second condition,** penicillin allergy, with its own evidence table. It still needs its own clinical review.
- [ ] **A hosted demo** that opens without installing anything. Built and tested: the visitor's browser runs the same
  Python code, so there is no server. It isn't published yet.

| Hearsay | FHIR condition | FHIR allergy |
|---|---|---|
| Not established, but written down | `unconfirmed` | `unconfirmed` |
| Possible | `unconfirmed` | `unconfirmed` |
| Probable | `provisional` | `unconfirmed` |
| Confirmed | `confirmed` | `confirmed` |
| Ruled out | `refuted` | `refuted` |

FHIR has fewer steps, so Hearsay's own word goes along as text. An unproven allergy is exported and never left out,
because a missing allergy reads as "no allergy".

![The patient's page: what the record says, how sure it is, what it is based on and what to ask.](docs/patient.png)

Left out on purpose: a chatbot, diagnosis prediction, and real patient data.

## Run it

Needs Python 3.11 or newer. No account or API key.

```sh
git clone https://github.com/agdanish/meko_hack
cd meko_hack
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m hearsay serve              # then open http://127.0.0.1:8000
.venv/bin/python -m hearsay demo               # the comparison in the terminal
.venv/bin/python -m hearsay test               # the 60 cases
.venv/bin/python -m pytest
```

On Windows, use `.venv\Scripts\` in place of `.venv/bin/`.

The server starts with six invented patients, and changes last until it stops. To see the whole loop:

1. **Patients:** type a new number such as P-101 and choose the example "Video-EEG report". The agent files it, reads it
   and asks for a clinician.
2. **Decisions:** read the report and rule epilepsy out.
3. **P-101's page:** add the example "Old problem list", which says "Epilepsy". It is held, and the ruling stands.
4. Check a drug order on the same page. It says to ask the prescriber first.

Each patient's page also links to the plain-words version and the FHIR download.

![The patients page: what each record says, and a form for handing an agent a new note.](docs/patients.png)

### With Docker

This is optional. It replaces the Python setup above.

```sh
docker build -t hearsay .
docker run --rm -p 127.0.0.1:8000:8000 hearsay    # then open http://127.0.0.1:8000
docker run --rm hearsay test                      # the 60 cases
```

Keep the `127.0.0.1:` in front of the port. There is no login, and without it other computers on your network could reach
the server.

### With your own agents

While the server runs, any MCP client on this computer can connect to `http://127.0.0.1:8000/mcp`. In Claude Code:

```sh
claude mcp add --transport http hearsay http://127.0.0.1:8000/mcp
```

Your agents then share one record with the web pages: whatever they file or claim shows up there, and anything that needs
a person waits under Decisions. The tools are `evidence_kinds`, `recall`, `file_document`, `propose` and `check_order`.

### As a web page with no server

```sh
.venv/bin/python -m hearsay site demo-site
.venv/bin/python -m http.server -d demo-site    # then open http://127.0.0.1:8000
```

To put it online with GitHub Pages, choose "GitHub Actions" under Settings > Pages, then run "Publish the demo" from the
Actions tab. Visitors download about 7 MB the first time, most of it from cdn.jsdelivr.net.

### With an AI reader

```sh
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
.venv/bin/python -m hearsay serve --reader ai     # notes added on the pages are read by the model
.venv/bin/python -m hearsay demo --reader ai
.venv/bin/python -m hearsay test --reader ai
```

This costs money, and the text of each note goes to Anthropic. The test makes 114 short requests to Claude Opus 5.6, one per different note. That model keeps
requests for 30 days, so use invented notes only.

### On Meko

```sh
cp .env.example .env        # add your Meko API key and a long random signing key
.venv/bin/python -m hearsay demo --live
.venv/bin/python -m hearsay serve --live        # the web pages on the same records
```

One run uses about 7 searches and 15 conversation turns, and prints the exact count. Meko Cloud's free allowance doesn't
renew, so use the offline demo or your own Meko for everyday work.

**Your own Meko** is free and needs no account. [Meko's installer](https://github.com/yugabyte/meko) works on Linux and
Apple Silicon Macs:

```sh
curl -fsSL https://mekodata.ai/install.sh | sh
meko token                  # use this as MEKO_API_KEY in .env, and set MEKO_URL=http://127.0.0.1:7777/mcp
```

To check Hearsay against it, on its own test datapacks:

```sh
MEKO_TEST_URL=http://127.0.0.1:7777/mcp MEKO_TEST_KEY="$(meko token)" .venv/bin/python -m pytest tests/test_real_meko.py
```

## How it uses Meko

| Meko feature | What Hearsay keeps there | Phase |
|---|---|---|
| Artifacts | Each original document. Its content hash gives its evidence id, and is checked again when a person reads it. | 1, 2 |
| Conversations | One for each patient: every document, claim and ruling in order, each with its reasoning. This is what the certainty rule reads, because Meko can return a conversation whole and says how long it is. It also shows up as decision traces. | 1 |
| Memories | The same claims, for other agents to find by searching | 1 |
| Collective memory (`memory_promote`) | Clinicians' rulings, so that every agent sees them | 1 |
| Context search | What each agent recalls before it acts: rulings and lessons from collective memory, and other agents' claims | 1 |
| Collective memory | Lessons about where certainty gets lost, without patient details | 2 |

![One patient's conversation in Meko's own web page: each document and claim in order, with a decision trace.](docs/meko.png)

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
| `hearsay/reader.py`, `ai_reader.py` | Read a status from a note, by word matching or with an AI model |
| `hearsay/scenario.py`, `demo.py` | The invented patients and the three-way comparison |
| `hearsay/cases.py`, `trial.py` | The 60 cases and the four-way test |
| `hearsay/app.py`, `desk.py`, `web/` | The server, the answers behind the pages, and the pages |
| `hearsay/plugin.py` | The MCP server for other agents |
| `hearsay/fhir.py`, `plain.py` | The FHIR export and the patient's wording |
| `hearsay/site.py`, `in_page.js` | The demo with no server |
| `Dockerfile` | The same server in a container |
| `tests/` | Tests for all of the above |

## Limits today

- Two questions only: was a collapse epileptic, and is this patient allergic to penicillin? A single seizure isn't the same
  as epilepsy, and the two share one label here. The 60 cases cover epilepsy only.
- The allergy rules don't separate a mild rash from a severe reaction, or an immediate reaction from a late one.
- The agents follow a script, and notes are read by word matching unless you choose the AI reader.
- Each document's type (witness account, video-EEG and so on) is given, not detected. An agent that files a letter as a
  witness account can get "probable" out of it, though never "confirmed" or "ruled out".
- Agents give their own names, and nothing checks them beyond refusing a clinician's name.
- Hearsay can show that an agent had read an earlier note, not that it copied it.
- A page notices changes made through the same server. It doesn't notice another program writing to the same Meko datapack
  until you reload.
- Only an exact copy is recognised. The same text with a new date, title or author counts as new evidence, so it can ask a
  clinician to look again. It can't undo "confirmed" or "ruled out", but it can strengthen a claim still marked "possible".
- One demo run makes about 100 calls to Meko, so it is slower on Meko Cloud than on your own computer.
- If Meko is slow rather than down, an order check can take a minute or more, even in an emergency.
- Clinicians are checked against a list of names. There is no login, so the server only answers this computer.
- Two rulings made at the same moment could get the same number.
- Use in a real hospital would need clinical testing, privacy and security work, and regulatory approval.

The page uses Atkinson Hyperlegible, under the SIL Open Font License.
