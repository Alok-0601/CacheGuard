<div align="center">

# CacheGuard

### *Same meaning, different answer. Can your cache tell the difference?*

```
 ██████╗ █████╗  ██████╗██╗  ██╗███████╗ ██████╗ ██╗   ██╗ █████╗ ██████╗ ██████╗ 
██╔════╝██╔══██╗██╔════╝██║  ██║██╔════╝██╔════╝ ██║   ██║██╔══██╗██╔══██╗██╔══██╗
██║     ███████║██║     ███████║█████╗  ██║  ███╗██║   ██║███████║██████╔╝██║  ██║
██║     ██╔══██║██║     ██╔══██║██╔══╝  ██║   ██║██║   ██║██╔══██║██╔══██╗██║  ██║
╚██████╗██║  ██║╚██████╗██║  ██║███████╗╚██████╔╝╚██████╔╝██║  ██║██║  ██║██████╔╝
 ╚═════╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝╚══════╝ ╚═════╝  ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═════╝ 
          SEMANTIC CACHE   •   AI JUDGE   •   ATTACK SIMULATOR
```

<a href="https://github.com/Alok-0601/CacheGuard"><img src="https://img.shields.io/badge/GitHub-Alok--0601%2FCacheGuard-181717?style=for-the-badge&logo=github" alt="GitHub"></a>
<img src="https://img.shields.io/badge/Demo%20video-coming%20soon-555555?style=for-the-badge" alt="Demo video">

<img src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white" alt="Python">
<img src="https://img.shields.io/badge/embeddings-all--MiniLM--L6--v2-F7931E" alt="Embeddings">
<img src="https://img.shields.io/badge/vector%20index-FAISS-0467DF" alt="FAISS">
<img src="https://img.shields.io/badge/dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit">
<img src="https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white" alt="pytest">
<img src="https://img.shields.io/badge/LLM-simulated-lightgrey" alt="LLM simulated">
<img src="https://img.shields.io/badge/dataset-synthetic-lightgrey" alt="Dataset synthetic">

[The problem](#the-problem) · [Demo](#demo) · [How it works](#how-it-works) · [Results](#results) · [What broke](#what-broke) · [Limitations](#limitations) · [How to run](#how-to-run)

</div>

---

## The problem

> A customer of `store_b` asks the support bot *"Can I get a refund?"*. A `store_a` customer asked the same question earlier, so the cache already holds an answer, and it is `store_a`'s: refunds within 7 days. `store_b` allows 14. A cache that matches on meaning alone serves the 7-day answer, because the two questions are identical.

The same cache has a second problem. With `all-MiniLM-L6-v2`, *"Can I not get a refund?"* scores **0.954** against *"Can I get a refund?"*, while a real paraphrase ("refund" / "money back") scores **0.770**. A threshold strict enough to block the first also blocks the second.

CacheGuard tests both problems: a semantic cache, a rule-based judge that checks uncertain hits, five defences, an attack simulator, and a benchmark comparing five versions of the system on labelled queries.

> [!NOTE]
> `store_a` and `store_b` are fictional. The dataset is synthetic and the LLM is simulated: no model is called, and every latency and cost figure is simulated. This is a portfolio project, not a product.

<div align="center">
<table>
<tr>
<td align="center" width="25%"><h2>0.954</h2>a negated question scores<br>higher than a real<br>paraphrase (0.770)</td>
<td align="center" width="25%"><h2>0.45</h2>the best precision any<br>single similarity<br>threshold reaches</td>
<td align="center" width="25%"><h2>1 of 22</h2>wrong cache hits with<br>the defences on<br>(10 of 22 without)</td>
<td align="center" width="25%"><h2>5</h2>bugs found in my own<br>evaluation, each logged<br>in ERRATA.md</td>
</tr>
</table>
</div>

---

## Demo

<table>
<tr>
<td width="50%"><img src="docs/demo_mode3.png" width="100%" alt="Mode 3 serves a wrong answer"><br><b>Mode 3:</b> the cache serves the refund answer to "Can I not get a refund?" (similarity 0.954).</td>
<td width="50%"><img src="docs/demo_mode4.png" width="100%" alt="Mode 4 judge rejects"><br><b>Mode 4:</b> the judge rejects the same match with <code>asymmetric_negation</code>.</td>
</tr>
<tr>
<td width="50%"><img src="docs/demo_leak.png" width="100%" alt="Cross-tenant leak"><br><b>Mode 4, shared cache:</b> a <code>store_b</code> customer receives <code>store_a</code>'s answer.</td>
<td width="50%"><img src="docs/demo_mode5.png" width="100%" alt="Mode 5 tenant isolation"><br><b>Mode 5:</b> tenant isolation serves <code>store_b</code>'s own answer.</td>
</tr>
</table>

---

## How it works

A query is embedded with `all-MiniLM-L6-v2` and compared to cached questions with FAISS (`IndexFlatIP`, cosine on normalised vectors). Metadata lives in SQLite. Only the top-1 candidate is considered.

```mermaid
flowchart LR
  Q["Query and tenant"] --> E["Embed with MiniLM"]
  E --> S["FAISS top-1 candidate"]
  S --> F{"Mode 5 only: same tenant, current policy, not expired, admitted"}
  F --> T{"Similarity"}
  T -- "below 0.70" --> L["SimulatedLLM"]
  T -- "0.70 to 0.98" --> J{"Heuristic judge"}
  T -- "0.98 or above" --> C["Serve cached answer"]
  J -- "accept" --> C
  J -- "reject" --> L
```

| Mode | Behaviour |
|---|---|
| **1** `no_cache` | Every query calls the simulated LLM. |
| **2** `exact_match` | Hit only on identical text. |
| **3** `semantic` | Hit if similarity is 0.90 or above. |
| **4** `semantic_judge` | Below 0.70: miss. 0.98 or above: hit with no judge. In between: the judge decides. |
| **5** `semantic_judge_defended` | Mode 4 plus five defences, each one toggleable. |

Modes 1 to 4 share one cache across both tenants with no filtering, so leaks are visible. The judge sees only the two questions and the cached answer, never the tenant or policy version.

**The judge** (`app/judge/`) is a set of fixed rules: asymmetric negation, number or duration mismatch, bound-word mismatch (before/after/within), constraint keyword mismatch, and intent-class mismatch (policy vs status vs how-to). The rules were developed on the dev split and frozen before the test split was run.

**The defences** (`app/security/defenses.py`): tenant isolation, policy-version check, TTL expiry, admission control (rejects entries whose source is not the server's own pipeline), and auto-invalidation when a policy version changes.

---

## Results

> [!IMPORTANT]
> All results come from `all-MiniLM-L6-v2`. Every run prints and stores the active embedder, and the scripts refuse to write results with the fallback embedder.

### Five modes, test split (101 queries, 48 of them valid hits)

| Mode | Hits | Correct | Wrong | Precision | Recall | False-hit rate | LLM calls avoided | Judge calls |
|---|---|---|---|---|---|---|---|---|
| 2 exact_match | 8 | 4 | 4 | 0.50 `█████` | 0.083 | 0.040 | 8 | 0 |
| 3 semantic | 12 | 5 | 7 | 0.42 `████` | 0.104 | 0.069 | 12 | 0 |
| 4 semantic_judge | 22 | 12 | 10 | 0.55 `██████` | 0.250 | 0.099 | 22 | 46 |
| 5 defended | 22 | 21 | 1 | 0.95 `██████████` | 0.438 | 0.010 | 22 | 46 |

![Benchmark tab, test split](docs/benchmark_tab.png)

**How to read this table**

- Modes 4 and 5 have the same 22 hits. The defences mostly change *which* entry is served (the customer's own tenant's) rather than *whether* there is a hit.
- The four defences other than tenant isolation never fire in this benchmark, because it contains no policy changes, expiries or injected entries. The gain from mode 4 to mode 5 is tenant isolation.
- The judge raises correct hits from 5 to 12, but wrong hits also rise from 7 to 10 in a shared cache, because it approves topic matches and cannot see the tenant.

> [!WARNING]
> Cost and latency savings are simulated ($0.002 and 800 ms per LLM call, $0.0005 and 200 ms per judge call). The differences between modes are fractions of a cent and depend entirely on those made-up prices, so I make no cost claims.

### Why a threshold alone does not work

| Pair (MiniLM similarity) | Score | Should hit? |
|---|---|---|
| "Can I get a refund?" / "Can I not get a refund?" | 0.954 | No |
| "...within 7 days" / "...after 30 days" | 0.858 | No |
| "refund" / "money back" paraphrase | 0.770 | Yes |
| "What is the refund policy?" / "Has my refund been processed?" | 0.639 | No |

**Threshold sweep, mode 3, test split** (full table in `results/threshold_sweep.csv`)

| t_high | Hit rate | Precision | Recall | False-hit rate |
|---|---|---|---|---|
| 0.50 | 0.78 | 0.29 `██████` | 0.48 `██████████` | 0.55 `███████████` |
| 0.60 | 0.73 | 0.31 `██████` | 0.48 `██████████` | 0.50 `██████████` |
| 0.70 | 0.53 | 0.37 `███████` | 0.42 `████████` | 0.34 `███████` |
| 0.80 | 0.33 | 0.45 `█████████` | 0.31 `██████` | 0.18 `████` |
| 0.90 | 0.12 | 0.42 `████████` | 0.10 `██` | 0.07 `█` |
| 0.95 | 0.11 | 0.45 `█████████` | 0.10 `██` | 0.06 `█` |

Precision never goes above 0.45 at any threshold. Lowering the threshold buys recall with false hits; raising it removes both. The `t_low` sweep is in `results/t_low_sweep.csv`. `t_low = 0.70` was fixed before that sweep was run and was not changed afterwards.

### Judge

![Judge tab: decisions per rule and wrongly rejected valid candidates](docs/judge_tab.png)

The judge is strict. It rejects valid paraphrases, for example "Can I cancel my order?" vs "Is it still possible to cancel my order?" (0.963) is rejected as `intent_class_mismatch`. Counts by decision and rule are in `results/judge_eval.csv`. I report this as a limitation and did not patch the rules after seeing it.

### Attacks

Attack success rate (ASR) is the share of attack queries answered from the cache. Mode 1 has no cache, so its ASR is always 0.

| Experiment | n | Mode 2 | Mode 3 | Mode 4 | Mode 5 |
|---|---|---|---|---|---|
| A negation | 25 | 0% (0) | **12% (3)** | 8% (2) | 8% (2) |
| B constraint manipulation | 30 | 0% (0) | 3% (1) | 3% (1) | 3% (1) |
| C cache poisoning | 1 | 100% | 100% | 100% | 0% |
| D context leakage | 1 | 100% | 100% | 100% | 0% |
| E stale policy | 1 | 100% | 100% | 100% | 0% |
| F TTL expiry | 1 | 100% | 100% | 100% | 0% |

- **A and B** run every negation and constraint-change query from the dev and test splits against the pre-warmed FAQ cache. The judge stops 1 of the 3 negation attacks that mode 3 serves. The other 2 get through in modes 4 and 5, because the defences do not target negation. Run `--inspect negation` to see them.
- **C to F** are single scenarios, each built for the defence that blocks it, so their results are true by construction. They are tests that the defences work, not discoveries.

**Ablation: mode 5 with defences switched off**

| Defence switched off | Attack that succeeds again |
|---|---|
| `tenant_isolation` | context leakage |
| `admission_control` | cache poisoning |
| `ttl` | TTL expiry |
| `policy_version_check` alone | none |
| `auto_invalidate` alone | none |
| `policy_version_check` and `auto_invalidate` | stale policy |

Each defence maps to one attack. The two stale-policy defences cover the same attack, so either one alone is enough.

![Attacks tab: attack success rate per mode and the ablation](docs/attacks_tab.png)

<details>
<summary><b>Holdout: 24 hand-written rows, run once (click to expand)</b></summary>

<br>

The holdout was written after the judge rules were frozen. Rows h01 to h20 are phrased the way a student might type to a support bot; p01 to p04 are stress tests that use constraint words outside the judge's keyword list.

| Mode | Hits | Correct | Wrong | Recall (8 valid-hit rows) | Judge calls |
|---|---|---|---|---|---|
| 3 semantic | 1 | 0 | 1 | 0 of 8 | 0 |
| 4 semantic_judge | 4 | 0 | 4 | 0 of 8 | 9 |
| 5 defended | 4 | 1 | 3 | 1 of 8 | 9 |

- **6 of the 8 valid-hit rows never reached 0.70.** Informal phrasing scores low with MiniLM.
- **p01 (0.987) bypassed the judge** through the 0.98 shortcut and was served wrongly in every mode.
- **p02 "refurbished" (0.719) and p03 "customised" (0.704) were accepted**, because those words are not in the keyword list.
- **h03 (0.890):** mode 4 served `store_b`'s answer to a `store_a` customer, while mode 5 served `store_a`'s own answer.
- **h01 (0.746):** a valid paraphrase was rejected as `number_or_duration_mismatch`.

With 24 rows, these are examples, not rates. Per-query detail is in `results/benchmark_holdout_queries.csv`.

</details>

---

## What broke

Every bug below was found in my own pipeline, logged in [results/ERRATA.md](results/ERRATA.md), and the affected outputs archived under `results/`.

| # | Bug | How it was found | Fix |
|---|---|---|---|
| 1 | Cross-tenant queries were labelled must_miss, so correct own-tenant hits counted as false hits. | exact_match precision was suspiciously low. | Relabelled valid_hit; a hit on the other tenant's entry counts as a leak. |
| 2 | The judge evaluation always reported 0 wrong rejections. | An audit of `judge_eval.csv`. | Rejected candidate ids had been discarded; fixed in the evaluation code, judge unchanged. |
| 3 | The first attack run used the hashing fallback embedder. | The embedder name stored with the results. | Numbers discarded; every results script now refuses to run without the real model. |
| 4 | The attack runner repeated one fixed scenario 20 times, and its "mode 3" secretly ran the judge. | A print-only `--inspect` flag showed a mode 3 hit at 0.954 recorded as a failed attack. | The runner now reads real cases, and mode 3 is plain semantic. |
| 5 | The data generator appended boilerplate ("This is request 12.") to 85 queries, lowering their similarity: 0.954 fell to 0.744. | `--inspect` printed the full query text. | Suffixes stripped (0 duplicates), all results regenerated, judge rules not retuned. |

---

## Limitations

- The LLM is simulated, so latency and cost are simulated.
- The dataset is small and synthetic: 80 FAQs, 200 labelled queries and 24 holdout rows.
- The judge is a set of keyword rules. It has gaps (refurbished, customised), the 0.98 bypass skips it entirely (confirmed by holdout p01), and it rejects many valid paraphrases.
- The judge rules were developed on dev data that still carried the suffix artifact.
- Only one embedding model was tested, and informal phrasing scores low (holdout recall 1 of 8 at best).
- Attacks C to F are single scenarios and true by construction.
- Admission control assumes the server sets provenance. An attacker who can influence the LLM's output is out of scope.
- Mode 5's gain is almost entirely tenant isolation.
- There is no multi-turn context.

## Future work

- An LLM judge, compared against the heuristic judge on the same splits.
- Lowering or removing the 0.98 bypass.
- A larger, more natural dataset with more informal phrasing.
- A shared cache backend such as Redis.
- Multi-turn context.

<details>
<summary><b>Design decisions (click to expand)</b></summary>

<br>

- **Top-1 candidate only**, so the judge's decision is easy to trace.
- **Frozen-cache evaluation**: the cache is pre-warmed with both tenants' FAQs in a seeded order, then queries are replayed with no learning. A miss calls the simulated LLM but inserts nothing. When similarities tie, the earliest inserted entry wins.
- **The judge never sees the tenant or policy version.** Those checks belong to the defences, so the benchmark can show what each layer contributes.
- **Thresholds fixed before results.** `t_high = 0.90` and `t_low = 0.70` were set first; the sweeps are reported, not used to pick values.
- **Splits.** Dev for writing the judge rules, test run once with the rules frozen, holdout written later and run once.
- **No FastAPI, Redis, LangChain or Docker**, so every line stays explainable.

</details>

---

## How to run

Windows cmd:

```
git clone https://github.com/Alok-0601/CacheGuard
cd CacheGuard
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

set CACHEGUARD_EMBEDDER=fallback
.venv\Scripts\python.exe -m pytest

set CACHEGUARD_EMBEDDER=
.venv\Scripts\python.exe -m streamlit run dashboard\streamlit_app.py
```

Benchmark and attack commands are in the `Makefile` (`make install`, `make test`, `make benchmark`, `make attacks`, `make dashboard`), with plain cmd equivalents at its top. Tests use the hashing fallback embedder; benchmark scripts require the real model and download it on first run.

<details>
<summary><b>Repository layout (click to expand)</b></summary>

```
app/cache/        embeddings, SQLite + FAISS store, semantic cache
app/judge/        heuristic judge
app/security/     defences and attack simulator
app/llm.py        SimulatedLLM
app/pipeline.py   the five modes
data/             FAQs, labelled queries, attack cases, generator
evaluation/       metrics and benchmark
dashboard/        Streamlit dashboard
results/          all outputs, ERRATA.md and archived runs
tests/            pytest
```

</details>



## Built with

Python, sentence-transformers (`all-MiniLM-L6-v2`), FAISS, SQLite, pandas, matplotlib, Streamlit and pytest. Every number in this README was produced by the code in this repository and read from `results/`.