# Pilgrim GEO evaluation

Offline assessment of the committed snapshot. Reproduce with `python -m scripts.evaluate`.

## Operational checks

Run `python -m pytest -q` separately. The scheduler test advances the weekly job three times with a controlled offline feed. The expected database counts are 2, 3, 3. This exercises the scheduler and collector with downstream steps isolated.

## Benchmark reliability

- 100/100 distinct nonblank answers across 25 questions, 2 models and 2 dates.
- 24/24 exported brand counts and denominators matched the recomputed values.
- 0/100 answers carried citation metadata. Assisted citation experiments are separate.
- Separate India Google AI Overview sample · 21 references from 2/5 searches. 3 unresolved.
- Identical brand sets on 45/50 matched model-question pairs (90.0%). Both sets were empty for 20 pairs.
- Positive overlap (micro Jaccard) was 34/40 (85.0%). This excludes shared absences.

## Brand visibility

Each answer counts at most once per brand. Multiple brands may appear together. Changes are percentage points.

| Brand | 2026-12-19 | 2026-12-21 | Change | Gained | Lost |
|---|---:|---:|---:|---:|---:|
| Pilgrim | 0/50 (0%) | 0/50 (0%) | +0.0 | 0 | 0 |
| Minimalist | 5/50 (10%) | 5/50 (10%) | +0.0 | 0 | 0 |
| Mamaearth | 23/50 (46%) | 24/50 (48%) | +2.0 | 3 | 2 |
| The Derma Co | 1/50 (2%) | 1/50 (2%) | +0.0 | 0 | 0 |
| Plum | 2/50 (4%) | 2/50 (4%) | +0.0 | 0 | 0 |
| WOW Skin Science | 6/50 (12%) | 5/50 (10%) | -2.0 | 0 | 1 |

## Brand detection stress test

Across 15 hand-labelled synthetic examples, 16 true positives, 0 false positives and 0 false negatives.
Micro precision 100.0%, recall 100.0%, F1 100.0%.
These are development examples used to tune the detector. They target aliases and ambiguous names. They cannot establish accuracy on real answers.


## Question and draft evidence

- 10/30 exported groups had multiple mentions. The rest are single observations.
- 29 groups had dates. 42 unique example links came from indusladies.com (2), parenting.firstcry.com (2), www.hairlosstalk.com (14), www.mumsnet.com (24).
- 3/3 drafts linked to a matching source thread and passed the limited phrase screen.

## Interpretation

Two dates give a repeatability check only. A zero measures the sampled answers and cannot establish market-wide absence. Editorial usefulness, semantic grouping quality, and factual accuracy require human review. A sleeping Render instance can miss a scheduled job. These offline checks do not verify unattended execution.
