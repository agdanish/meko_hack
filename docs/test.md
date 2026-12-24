# The 60-case test

[Back to the README](../README.md).

60 invented cases, 148 notes, with awkward wording such as "seizure disorder", "fits", "no history of epilepsy" and
"mother has epilepsy". The same cases go through four setups. Run it with `python -m hearsay test`.

These results use the word matcher:

| Setup | Record too sure | True diagnosis held back | Claims sent to a person |
|---|---|---|---|
| No check | 37 of 60 | 6 of 23 | 0 |
| Two agents agree | 29 of 60 | 19 of 23 | 0 |
| A person reviews every claim | 0 of 60 | 0 of 23 | 137 |
| Hearsay | 2 of 60 | 3 of 23 | 24 |

"Too sure" means the record ends up claiming more than it should, or rules out something that wasn't ruled out.

**Read these numbers with care:**

- The cases and their right answers were written alongside the rule, not by a clinician. They show how the rule behaves,
  not how accurate it would be in a hospital.
- "A person reviews every claim" is perfect because the test assumes that person is always right. Hearsay gets the same
  perfect person for the claims it sends. The first two setups never ask anyone.
- The word matcher misread 17 of the 148 notes, for example "Partner has epilepsy. Patient is well."
- The word matcher was changed after the first run of this test. It used to read "I doubt this is epilepsy" as a
  statement that the patient has epilepsy. The fix covers doubt in general, but one of these cases, F4, contains such a
  sentence, so the test is no longer blind to it. Before the fix, "Record too sure" was 38 for no check, 30 for two
  agents and 3 for Hearsay. The other columns didn't change.
- It still misses some doubts. Of 25 new doubtful sentences written after the fix, it read 8 as likely or certain, for
  example "He has always disputed the epilepsy." The old version read 21 of them that way.

The cases Hearsay gets wrong, all from the group written to be hard:

| Case | The record says | It should say | Why |
|---|---|---|---|
| F1 | Not established | Confirmed | The proof is at another hospital and only a letter mentions it |
| F2 | Not established | Confirmed | Ten years of treatment, but no original evidence on file |
| F3 | Probable | Possible | The witness describes what sounds like a faint, and any witness account counts the same |
| F6 | Possible | Probable | The word matcher doesn't know the word "fits" |
| F7 | Probable | Possible | Second-hand talk was filed as a witness account |

F1 and F2 matter most: a true, long-standing diagnosis looks unproven until someone files the original evidence.
