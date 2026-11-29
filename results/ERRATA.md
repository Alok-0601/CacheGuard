# Errata

## Run 1 labelling bug

Cross-tenant queries were labelled `must_miss`, but their text was the querying tenant's own canonical question. Correct own-tenant hits were therefore scored as false hits; the reported exact-match precision of 0.429 was mostly this error. The dataset now labels these rows `valid_hit` with the querying tenant's own `gold_faq_id`, and evaluation checks both the FAQ id and tenant/policy version of a cache entry.