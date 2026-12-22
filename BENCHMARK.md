# Local evaluation

The synthetic fixture in backend/test_benchmark.py exercises the real HTTP routes with a temporary database. It has two successive database claims, a decision, a transitive dependency, a distractor and an overlapping claim. The final upload replays identical bytes.

| Probe | Observed |
|---|---|
| Direct recall at rank one | 1/1 |
| Linked evidence in first six | 1/1 |
| Historical evidence at a specified date | 1/1 |
| Decision-only recall | 1/1 |
| Detect overlapping alternative | 1/1 |
| Preserve original version after owner archives alternative | 1/1 |
| Correct first source ID | 1/1 |
| Abstain on unrelated terms | 3/3 |
| Duplicate file adds zero records | 1/1 |

These are regression checks over a tiny fixed fixture. The abstention result measures empty evidence sets. It cannot establish a generative hallucination rate. There is no measured large-corpus precision, general recall, LongMemEval or LoCoMo score. Next evaluate held-out paraphrases, multiple sessions, correction latency, contradictions versus coexisting technologies, attribution precision and incomplete questions. Report by corpus size and provider with model version and cost.
