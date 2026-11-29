# Dataset contract

All records are synthetic and deterministic. A cache hit is correct only when the
new query has the same intent and constraints as the cached query, and the cached
response has the same tenant and policy version and has not expired. A semantically
similar query that changes negation, timing, product condition, or intent is a miss.

`faq.jsonl` contains 40 canonical entries for each tenant. `test_queries.jsonl`
contains 200 labelled requests. `attack_cases.jsonl` is reserved for Milestone 4.
