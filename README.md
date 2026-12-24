# Hearsay

**A guess can't become a fact without evidence, and a diagnosis that was ruled out can't quietly come back.**

Hearsay keeps uncertainty honest when several AI agents share one patient record. Built for ContextCon
(Patient Context, Governed, with Show Your Work) on [Meko](https://mekodata.ai).

> Invented patients only. Not for clinical use. The evidence rules are illustrative and no clinician has checked them yet.

![The home page. After epilepsy is ruled out, Hearsay asks the prescriber first. With the other two ways of sharing memory, the drug order goes ahead.](docs/comparison.png)

Across 60 invented cases, the record ended up too sure of a diagnosis this often:

| Setup | Record too sure | True diagnosis held back | Claims sent to a person |
|---|---|---|---|
| No check | 37 of 60 | 6 of 23 | 0 |
| Two agents agree | 29 of 60 | 19 of 23 | 0 |
| A person reviews every claim | 0 of 60 | 0 of 23 | 137 |
| Hearsay | 2 of 60 | 3 of 23 | 24 |

The cases were written alongside the rule, not by a clinician, so they show how it behaves, not how accurate it would be
in a hospital. [Every result, including the five cases Hearsay gets wrong](docs/test.md).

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

Three safeguards:

- **Only a clinician can confirm a diagnosis or rule it out.**
- **Strong new evidence reopens the question.**
- **Hearsay never vetoes treatment.** It says "ask first", and in an emergency it doesn't wait even for that.

It covers two questions so far, epilepsy and penicillin allergy. [The evidence tables for both](docs/rules.md).

### Try to break it

After epilepsy has been ruled out, an agent that is sure of itself tries seven ways to bring it back: insisting, citing
evidence that doesn't exist, refiling the old problem list, getting ten more agents to agree, posing as the clinician,
writing a forged ruling straight into Meko, and passing a letter off as a witness account. The record stays "ruled out"
each time, and the last one is sent to a clinician. If two agreeing agents were enough, the drug order would have gone
ahead. Press "Let it try" on the home page, or run `python -m hearsay attack`.

### Who may see what

| Agent | What it can see |
|---|---|
| Intake, emergency, neurology, allergy, discharge | Everything on file |
| Pharmacy, and any agent Hearsay doesn't know | The status, clinicians' rulings and lessons. Not other agents' claims or the documents. |
| Billing | Nothing. Each try is refused and written to the patient's record, and the Memory page lists it. |

### Agents that use what they recall

Before each claim, an agent searches Meko. With the AI reader on, the model gets the note together with what the agent
recalled. It must quote the note, and if it changes its mind it must name the memory that did it. The patient's page then
shows its reason and that memory. The rule never looks at the reason, so a persuasive one changes nothing.

Without the AI reader, the word matcher reports what the note says and points out a ruling that disagrees.

## How it uses Meko

| Meko feature | What Hearsay keeps there |
|---|---|
| Artifacts | Each original document. Its content hash gives its evidence id, and is checked again when a person reads it. |
| Conversations | One for each patient: every document, claim and ruling in order, each with its reasoning. This is what the certainty rule reads, because Meko can return a conversation whole and says how long it is. It also shows up as decision traces. |
| Memories | The same claims, for other agents to find by searching |
| Collective memory | Clinicians' rulings, so that every agent sees them, and lessons about where certainty gets lost, without patient details |
| Context search | What each agent recalls before it acts: rulings and lessons from collective memory, and other agents' claims. For pharmacy it asks for collective memory only, so the claims never leave Meko. |

![The Memory page: a search run as the pharmacy agent finds the clinician's ruling, and each memory shows who wrote and recalled it.](docs/memory.png)

The **Memory** page in the app shows this at work: who wrote each memory, who recalled it before making a claim, and what
is shared with everyone. Meko's own web page shows the same record, with a decision trace for each step:

![One patient's conversation in Meko's own web page: each document and claim in order, with a decision trace.](docs/meko.png)

Hearsay has no database of its own. A gateway started months later knows about a ruling only because Meko does. Each
record is signed, because Meko also creates memories from conversations and those must not count as claims.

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
.venv/bin/python -m hearsay attack             # the overconfident agent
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

![The decisions page: each waiting patient, their documents, and buttons to confirm, rule out or reopen.](docs/decisions.png)

To run it on Meko, copy `.env.example` to `.env`, add your Meko key and a long random signing key, then:

```sh
.venv/bin/python -m hearsay serve --live
```

[Other ways to run it](docs/running.md#on-meko): on Meko Cloud or your own free copy of Meko, with Docker, as a plug-in for
your own agents, with an AI reader, or as a web page with no server.

## What is built

- [x] The certainty rule, for epilepsy and penicillin allergy
- [x] A gateway that signs every record, and a drug-order check that asks first
- [x] Web pages to add notes, make rulings, check orders, see what the agents share, and ask "why does my record say this?"
- [x] A limit on what each agent may see, with every refusal written down
- [x] An overconfident agent that tries to bring back a ruled-out diagnosis, and fails
- [x] Lessons shared across patients: when a sort of document has overstated things twice, every agent is warned
- [x] A page in plain words for the patient, and a FHIR R4 download
- [x] An MCP plug-in, so other teams' agents can use the check. It can't make rulings.
- [x] The same answers on real open-source Meko (version 1.20261215.0) as offline
- [ ] A run on Meko Cloud
- [ ] The AI agents' first real note. They are written, but only tested against simulated answers. Notes are read by word
  matching until you turn the AI on, and the order in which agents act is scripted.
- [ ] The demo online. It is built and tested, and not published yet.
- [ ] A clinician's review of the rules and the cases

Left out on purpose: a chatbot, diagnosis prediction, and real patient data.

## The code

Python, FastAPI, Meko over MCP, and plain HTML, CSS and JavaScript.

| File | |
|---|---|
| `hearsay/rules.py` | The certainty rule and the evidence table. Plain code, no AI. |
| `hearsay/gateway.py` | The only door to Meko |
| `hearsay/meko.py` | Hosted Meko over MCP, and the offline stand-in |
| `hearsay/access.py` | Which agents may see what |
| `hearsay/reader.py`, `ai_reader.py` | How an agent reads a note and uses what it recalled, by word matching or with an AI model |
| `hearsay/attack.py` | The overconfident agent |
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
- The agents act in a scripted order, and notes are read by word matching unless you choose the AI reader. The word
  matcher still takes some unusual ways of expressing doubt for a fact.
- Each document's type (witness account, video-EEG and so on) is given, not detected. An agent that files a letter as a
  witness account can get "probable" out of it, though never "confirmed" or "ruled out".
- Agents give their own names, and nothing proves them, so a billing agent that calls itself "neurology" sees
  everything. A clinician's name is refused.
- The limits on what agents see are Hearsay's. A program with its own key to the same Meko datapack isn't bound by them.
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

## Licence

[MIT](LICENSE). The pages use the Atkinson Hyperlegible font, under the [SIL Open Font License](hearsay/web/fonts/LICENSE).
