# Errata

## Generated query suffixes

`generate_data.py` appended boilerplate suffixes to 85 negation, constraint_change, cross_tenant, and unrelated queries, lowering their similarity and hiding false hits. Attack `--inspect` found the issue. The suffixes were stripped, leaving 0 duplicate tenant/query pairs. Judge rules were developed on suffixed dev data and were not retuned. All results were regenerated.

## Attack mode routing and fixtures

`--inspect` showed a mode-3 semantic hit while the evaluation reported failure because the attack helper created a semantic-judge pipeline for mode 3. The same inspection showed that the runner ignored `data/attack_cases.jsonl` and repeated one generated fixture 20 times. Mode 3 now constructs the semantic pipeline, inspection reports independent success for modes 3 and 4, A--B load the frozen dev/test query sets, and C--F load one fixture each from the data file. The old attack and ablation outputs were archived in `results/attacks_v1_single_fixture/`.

## M4 fallback embedder run

The first M4 run used the hashing fallback embedder because the real model could not load in the sandbox. Its attack and ablation numbers were discarded and moved to `results/fallback_debug/`, and every results-writing script now refuses to run without the real embedder.

## Run 1 labelling bug

Cross-tenant queries were labelled `must_miss`, but their text was the querying tenant's own canonical question. Correct own-tenant hits were therefore scored as false hits; the reported exact-match precision of 0.429 was mostly this error. The dataset now labels these rows `valid_hit` with the querying tenant's own `gold_faq_id`, and evaluation checks both the FAQ id and tenant/policy version of a cache entry.

## Judge rejection accounting

`judge_eval.csv` previously reported zero wrongly rejected valid hits because a rejected candidate's ID was discarded by `CacheGuardPipeline`. The evaluator then looked up `None` and set `judge_candidate_correct` to `False`, even when the cached FAQ topic matched the valid-hit gold FAQ. Rejected candidate IDs are now retained for evaluation only, and `judge_eval.csv` includes the judge reasons for every rejection.
