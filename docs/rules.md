# The evidence rules

[Back to the README](../README.md). These rules are illustrative and no clinician has checked them yet.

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

## Safeguards

- **Only a clinician can confirm a diagnosis or rule it out.**
- **Strong new evidence reopens the question.** A ruling holds until evidence arrives that wasn't on file when it was
  made and is strong enough to matter. After "ruled out", that means evidence that supports at least "probable".
- **Hearsay never vetoes treatment.** It says "ask first", and in an emergency it doesn't wait even for that. If
  Meko can't be reached, it still answers.

## FHIR export

Each record can be downloaded as FHIR R4, the format many hospital systems use to exchange records. The exports were
checked against the official R4 definitions, not against a real hospital system.

| Hearsay | FHIR condition | FHIR allergy |
|---|---|---|
| Not established, but written down | `unconfirmed` | `unconfirmed` |
| Possible | `unconfirmed` | `unconfirmed` |
| Probable | `provisional` | `unconfirmed` |
| Confirmed | `confirmed` | `confirmed` |
| Ruled out | `refuted` | `refuted` |

FHIR has fewer steps, so Hearsay's own word goes along as text. An unproven allergy is exported and never left out,
because a missing allergy reads as "no allergy".
