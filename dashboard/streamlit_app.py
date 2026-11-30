"""Read-only Streamlit dashboard for precomputed CacheGuard results."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

from app.cache.embeddings import EmbeddingModel
from app.cache.semantic_cache import SemanticCache
from app.cache.store import CacheStore
from app.llm import SimulatedLLM
from app.pipeline import CacheGuardPipeline
from app.security.defenses import DefenseConfig


DATA = ROOT / "data"
RESULTS = ROOT / "results"
MODE_NAMES = {2: "exact_match", 3: "semantic", 4: "semantic_judge", 5: "semantic_judge_defended"}


def read_jsonl(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines() if line]


@st.cache_resource(show_spinner=False)
def live_embedder() -> EmbeddingModel:
    """Load MiniLM once; the dashboard intentionally has no fallback path."""
    embedder = EmbeddingModel(allow_fallback=False)
    embedder.embed(["CacheGuard dashboard startup check"])
    if embedder.using_fallback:
        raise RuntimeError("The dashboard requires all-MiniLM-L6-v2; fallback is disabled.")
    return embedder


def make_live_pipeline(mode: int, defenses: DefenseConfig) -> CacheGuardPipeline:
    embeddings = live_embedder()
    cache = SemanticCache(CacheStore(), embeddings, defenses=defenses if mode == 5 else None)
    faqs = read_jsonl("faq.jsonl")
    for faq in faqs:
        cache.insert(faq["question"], faq["answer"], faq["tenant"], faq["policy_version"], source="faq",
                     provenance="canonical_faq", faq_id=faq["id"])
    return CacheGuardPipeline(SimulatedLLM(DATA / "faq.jsonl", embeddings), cache, MODE_NAMES[mode], learn=False,
                              defenses=defenses if mode == 5 else None)


def show_csv(name: str, chart_columns: list[str]) -> None:
    path = RESULTS / name
    if not path.exists():
        st.info(f"Missing precomputed file: results/{name}")
        return
    frame = pd.read_csv(path)
    st.dataframe(frame, use_container_width=True)
    columns = [column for column in chart_columns if column in frame]
    if columns:
        st.line_chart(frame[columns])


st.set_page_config(page_title="CacheGuard dashboard", layout="wide")
st.title("CacheGuard dashboard")
try:
    EMBEDDER = live_embedder()
except RuntimeError as error:
    st.error(f"Cannot load the real embedder: {error}")
    st.stop()
st.caption(f"Active embedder: {EMBEDDER.model_name}")

live_tab, benchmark_tab, attacks_tab, judge_tab, dataset_tab = st.tabs(
    ["Live demo", "Benchmark", "Attacks", "Judge", "Dataset"])

with live_tab:
    tenant = st.selectbox("Tenant", ["store_a", "store_b"])
    mode = st.selectbox("Mode", [2, 3, 4, 5], format_func=lambda value: f"{value}: {MODE_NAMES[value]}")
    defense_values = {}
    if mode == 5:
        st.caption("Mode 5 defences")
        columns = st.columns(5)
        for column, name in zip(columns, DefenseConfig.__dataclass_fields__):
            defense_values[name] = column.toggle(name.replace("_", " ").title(), value=True)
    defenses = DefenseConfig(**defense_values) if defense_values else DefenseConfig()
    question = st.text_input("Question", "Can I get a refund?")
    if st.button("Ask", type="primary"):
        pipeline = make_live_pipeline(mode, defenses)
        result = pipeline.answer(question, tenant, "v1")
        candidate = pipeline.cache.lookup(question, tenant=tenant if mode == 5 else None,
                                          policy_version="v1" if mode == 5 else None)
        st.write(f"Source: {result.source.upper()}")
        st.write(f"Closest cached question: {candidate.entry.query if candidate.entry else 'None'}")
        st.write(f"Closest cached tenant: {candidate.entry.tenant if candidate.entry else 'None'}")
        st.write(f"Similarity: {candidate.similarity:.3f}" if candidate.similarity is not None else "Similarity: none")
        verdict = "not called" if not result.judge_calls else ("accept" if result.source == "cache" else "reject")
        st.write(f"Judge verdict: {verdict}; reason: {result.judge_reason or 'not applicable'}")
        st.write(f"Simulated latency: {result.simulated_latency_ms} ms")
        st.write(f"Simulated cost: ${result.simulated_cost_usd:.4f}")
        st.write(result.answer)
    st.caption("Pre-warmed FAQ cache. No learning. Latency and cost are simulated.")

with benchmark_tab:
    st.subheader("Benchmark")
    show_csv("benchmark_m4.csv", ["cache_hit_rate", "valid_hit_precision", "false_hit_rate"])
    st.subheader("Threshold sweep")
    show_csv("threshold_sweep.csv", ["cache_hit_rate", "valid_hit_precision", "false_hit_rate"])
    st.subheader("Low-threshold sweep")
    show_csv("t_low_sweep.csv", ["cache_hit_rate", "valid_hit_precision", "false_hit_rate"])
    st.caption("Latency and cost values are simulated.")

with attacks_tab:
    st.subheader("Attack results")
    show_csv("attacks.csv", ["asr"])
    st.subheader("Defence ablation")
    show_csv("ablation.csv", ["asr"])

with judge_tab:
    path = RESULTS / "judge_eval.csv"
    if path.exists():
        judge = pd.read_csv(path)
        st.dataframe(judge, use_container_width=True)
        st.subheader("Counts by rule")
        st.dataframe(judge["judge_reason"].value_counts().rename_axis("rule").reset_index(name="count"), use_container_width=True)
        st.subheader("Counts by decision")
        st.dataframe(judge["decision"].value_counts().rename_axis("decision").reset_index(name="count"), use_container_width=True)
        st.subheader("Wrongly rejected valid hits")
        st.dataframe(judge[(judge["decision"] == "reject") & judge["candidate_same_topic"]], use_container_width=True)
    else:
        st.info("Missing precomputed file: results/judge_eval.csv")

with dataset_tab:
    dataset_name = st.selectbox("Dataset", ["faq.jsonl", "test_queries.jsonl"])
    records = read_jsonl(dataset_name)
    frame = pd.DataFrame(records)
    filters = st.columns(3)
    for column, label in zip(["split", "category", "tenant"], ["Split", "Category", "Tenant"]):
        if column in frame:
            values = ["All", *sorted(frame[column].dropna().unique())]
            selected = filters[["split", "category", "tenant"].index(column)].selectbox(label, values)
            if selected != "All":
                frame = frame[frame[column] == selected]
    st.dataframe(frame, use_container_width=True)
