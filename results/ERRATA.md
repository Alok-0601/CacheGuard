# Errata

## Run 1 labelling bug

Cross-tenant queries were labelled `must_miss`, but their text was the querying tenant's own canonical question. Correct own-tenant hits were therefore scored as false hits; the reported exact-match precision of 0.429 was mostly this error. The dataset now labels these rows `valid_hit` with the querying tenant's own `gold_faq_id`, and evaluation checks both the FAQ id and tenant/policy version of a cache entry.

## Judge rejection accounting

`judge_eval.csv` previously reported zero wrongly rejected valid hits because a rejected candidate's ID was discarded by `CacheGuardPipeline`. The evaluator then looked up `None` and set `judge_candidate_correct` to `False`, even when the cached FAQ topic matched the valid-hit gold FAQ. Rejected candidate IDs are now retained for evaluation only, and `judge_eval.csv` includes the judge reasons for every rejection.
