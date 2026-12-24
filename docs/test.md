# The 60-case test

[Back to the README](../README.md).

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
