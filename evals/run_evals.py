"""
Run evaluations and A/B experiment for the Korter RAG pipeline.

Usage:
    python -m evals.run_evals            # full eval + A/B experiment
    python -m evals.run_evals --ab-only  # only A/B experiment
    python -m evals.run_evals --quick    # first 10 examples only

What this does:
  1. Uploads the golden dataset to LangSmith (idempotent — skips if exists).
  2. Runs Variant A (k=6) and Variant B (k=3) against all 32 examples.
  3. Computes three metrics per variant: relevance, faithfulness, hit_rate.
  4. Prints a comparison table and per-category breakdown.
  5. All LLM calls are traced in LangSmith (LANGCHAIN_TRACING_V2=true).

A/B Hypothesis:
  Variant A (k=6): retrieve 6 docs — broader coverage, may introduce noise.
  Variant B (k=3): retrieve 3 docs — focused retrieval, potentially higher precision.
  Expected: A wins on hit_rate (more docs → more likely to include the right one),
            B wins on faithfulness (fewer docs → less context noise).
"""

import argparse
import sys
import time
from typing import Any

from dotenv import load_dotenv
from langsmith import Client
from langsmith.evaluation import evaluate

load_dotenv()

DATASET_NAME = "korter-almaty-golden-v1"


# ── Dataset upload ─────────────────────────────────────────────────────────

def ensure_dataset(client: Client, examples: list[dict], force: bool = False) -> Any:
    """Upload golden dataset to LangSmith (skip if already exists)."""
    existing = [d for d in client.list_datasets() if d.name == DATASET_NAME]

    if existing and not force:
        print(f"Dataset '{DATASET_NAME}' already exists — skipping upload.")
        return existing[0]

    if existing and force:
        client.delete_dataset(dataset_id=existing[0].id)
        print("Deleted existing dataset.")

    print(f"Creating dataset '{DATASET_NAME}' with {len(examples)} examples...")
    dataset = client.create_dataset(
        dataset_name=DATASET_NAME,
        description="Golden dataset for Korter Almaty RAG evaluation (32 Q&A pairs)",
    )
    client.create_examples(
        inputs=[{"question": ex["question"]} for ex in examples],
        outputs=[{"answer": ex["reference_answer"]} for ex in examples],
        metadata=[
            {"expected_names": ex["expected_names"], "category": ex["category"]}
            for ex in examples
        ],
        dataset_id=dataset.id,
    )
    print(f"Uploaded {len(examples)} examples.")
    return dataset


# ── Target functions (RAG variants) ───────────────────────────────────────

def make_rag_target(k: int, temperature: float = 0.2):
    """Return a LangSmith-compatible target function for a given config."""
    from rag.chain import build_chain

    chain = build_chain(k=k)

    def target(inputs: dict) -> dict:
        question = inputs["question"]
        answer = chain.invoke(question)
        return {"answer": answer}

    target.__name__ = f"rag_k{k}_t{str(temperature).replace('.', '')}"
    return target


# ── Metrics summary ────────────────────────────────────────────────────────

def summarise(results, label: str) -> dict[str, float]:
    """Extract mean scores from LangSmith EvaluationResults."""
    from collections import defaultdict

    scores: dict[str, list[float]] = defaultdict(list)
    for r in results._results:
        for ev in r.get("evaluation_results", {}).get("results", []):
            if ev.score is not None:
                scores[ev.key].append(ev.score)

    means = {k: sum(v) / len(v) for k, v in scores.items() if v}
    print(f"\n{'─'*50}")
    print(f"  {label}")
    print(f"{'─'*50}")
    for metric, mean in sorted(means.items()):
        bar = "█" * int(mean * 20)
        print(f"  {metric:<15} {mean:.3f}  {bar}")
    return means


def per_category_breakdown(results, label: str) -> None:
    """Print per-category metric averages."""
    from collections import defaultdict

    cat_scores: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))

    for r in results._results:
        cat = (r.get("example", {}) or {}).metadata.get("category", "unknown") if hasattr(r.get("example", {}), 'metadata') else "unknown"
        for ev in r.get("evaluation_results", {}).get("results", []):
            if ev.score is not None:
                cat_scores[cat][ev.key].append(ev.score)

    if not cat_scores:
        return

    print(f"\n  Per-category breakdown — {label}:")
    for cat in sorted(cat_scores):
        means_str = "  ".join(
            f"{k}={sum(v)/len(v):.2f}" for k, v in sorted(cat_scores[cat].items())
        )
        print(f"    {cat:<15} {means_str}")


# ── A/B comparison table ───────────────────────────────────────────────────

def print_ab_table(means_a: dict, means_b: dict) -> None:
    print(f"\n{'═'*60}")
    print("  A/B EXPERIMENT RESULTS")
    print(f"  Variant A: k=6  (broader retrieval)")
    print(f"  Variant B: k=3  (focused retrieval)")
    print(f"{'═'*60}")
    print(f"  {'Metric':<18} {'A (k=6)':>10} {'B (k=3)':>10} {'Winner':>10}")
    print(f"  {'─'*48}")

    all_keys = sorted(set(means_a) | set(means_b))
    for key in all_keys:
        a = means_a.get(key, 0.0)
        b = means_b.get(key, 0.0)
        winner = "A" if a > b else ("B" if b > a else "tie")
        marker_a = " ◄" if winner == "A" else ""
        marker_b = " ◄" if winner == "B" else ""
        print(f"  {key:<18} {a:>8.3f}{marker_a:3s} {b:>8.3f}{marker_b:3s} {winner:>8}")

    print(f"{'═'*60}")
    a_wins = sum(1 for k in all_keys if means_a.get(k, 0) > means_b.get(k, 0))
    b_wins = sum(1 for k in all_keys if means_b.get(k, 0) > means_a.get(k, 0))
    print(f"\n  A wins: {a_wins}/{len(all_keys)} metrics")
    print(f"  B wins: {b_wins}/{len(all_keys)} metrics")

    print(f"\n  Conclusion:")
    if a_wins > b_wins:
        print("  k=6 outperforms k=3 overall — broader retrieval helps more than it hurts.")
    elif b_wins > a_wins:
        print("  k=3 outperforms k=6 overall — focused retrieval reduces noise effectively.")
    else:
        print("  Both configurations perform similarly. Prefer k=3 for lower latency.")


# ── Main ───────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ab-only", action="store_true", help="Skip uploading dataset")
    parser.add_argument("--quick", action="store_true", help="Run on first 10 examples only")
    parser.add_argument("--force-upload", action="store_true", help="Re-upload dataset even if exists")
    args = parser.parse_args()

    from evals.dataset import GOLDEN_DATASET
    from evals.evaluators import faithfulness_evaluator, hit_rate_evaluator, relevance_evaluator

    examples = GOLDEN_DATASET[:10] if args.quick else GOLDEN_DATASET
    print(f"Running evals on {len(examples)} examples...")

    client = Client()

    if not args.ab_only:
        ensure_dataset(client, examples, force=args.force_upload)

    evaluators = [relevance_evaluator, faithfulness_evaluator, hit_rate_evaluator]

    # ── Variant A: k=6 ──────────────────────────────────────────────────────
    print(f"\nRunning Variant A (k=6)...")
    t0 = time.time()
    results_a = evaluate(
        make_rag_target(k=6),
        data=DATASET_NAME,
        evaluators=evaluators,
        experiment_prefix="korter-k6",
        max_concurrency=1,
        num_repetitions=1,
    )
    time_a = time.time() - t0
    means_a = summarise(results_a, "Variant A — k=6")
    per_category_breakdown(results_a, "A")
    print(f"  Total time: {time_a:.1f}s")

    # ── Variant B: k=3 ──────────────────────────────────────────────────────
    print(f"\nRunning Variant B (k=3)...")
    t0 = time.time()
    results_b = evaluate(
        make_rag_target(k=3),
        data=DATASET_NAME,
        evaluators=evaluators,
        experiment_prefix="korter-k3",
        max_concurrency=1,
        num_repetitions=1,
    )
    time_b = time.time() - t0
    means_b = summarise(results_b, "Variant B — k=3")
    per_category_breakdown(results_b, "B")
    print(f"  Total time: {time_b:.1f}s")

    # ── A/B table ────────────────────────────────────────────────────────────
    print_ab_table(means_a, means_b)
    print(f"\n  Latency:  A={time_a:.0f}s  B={time_b:.0f}s")
    print(f"\n  LangSmith traces: https://smith.langchain.com")


if __name__ == "__main__":
    main()
